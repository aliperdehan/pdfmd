"""Word/OpenDocument output: page setup and fonts written into the reference document, and the
reference document found beside the source. The slow checks need Pandoc (and LibreOffice for the
one that renders); they skip without."""

from __future__ import annotations

import io
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock
from xml.etree import ElementTree

sys.path.insert(0, str(Path(__file__).resolve().parent))  # tests/, for isolation_support
import isolation_support  # noqa: E402,F401  (the run's own cache, config and data folders: never the real ones)

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import os as _os, tempfile as _tempfile  # noqa: E402
_os.environ["PDFMD_CONFIG"] = ""
_os.environ["XDG_CONFIG_HOME"] = _tempfile.mkdtemp(prefix="pdfmd-test-config-")
_os.environ["APPDATA"] = _os.environ["XDG_CONFIG_HOME"]

import pdfmd  # noqa: E402
from pdfmd_office import (OfficeSpec, docx, length_to_twips, office_font, parse_geometry, parse_paper,  # noqa: E402
                          patch_reference, spec_from_metadata)

PANDOC = shutil.which("pandoc")
SOFFICE = shutil.which("soffice") or ("/Applications/LibreOffice.app/Contents/MacOS/soffice"
                                      if Path("/Applications/LibreOffice.app/Contents/MacOS/soffice").exists() else None)


class ReferenceDefaultsProbe(unittest.TestCase):
    def test_timed_out_defaults_lookup_reports_the_office_reference_error(self):
        from pdfmd_base import RESULT_LISTENER, UsageError
        from pdfmd_office.route import office_reference_document

        with tempfile.TemporaryDirectory() as folder:
            document = Path(folder) / "doc.md"
            events = []
            token = RESULT_LISTENER.set(lambda event, *args: events.append((event, *args)))
            self.addCleanup(RESULT_LISTENER.reset, token)
            with mock.patch("pdfmd_config.pandoc_defaults.defaults_value",
                            side_effect=subprocess.TimeoutExpired("pandoc", 1)):
                with self.assertRaisesRegex(UsageError, "--defaults"):
                    with office_reference_document(document, [], [], "docx", document.with_suffix(".docx"),
                                                   ["--defaults=style.yaml"], None, print):
                        self.fail("the reference document was not checked")
            self.assertEqual([fields[:2] for event, *fields in events if event == "diagnostic"],
                             [["error", "office-defaults-timeout"]])


    def test_timed_out_suffix_probe_reports_a_note_and_keeps_local_defaults(self):
        from pdfmd_base import RESULT_LISTENER
        from pdfmd_config import pandoc_defaults
        from pdfmd_office import route

        pandoc_defaults._pandoc_appends_defaults_suffix.cache_clear()
        self.addCleanup(pandoc_defaults._pandoc_appends_defaults_suffix.cache_clear)
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            document = root / "doc.md"
            (root / "style.yaml").write_text("reference-doc: reference.docx\n", encoding="utf-8")
            (root / "reference.docx").touch()
            events = []
            token = RESULT_LISTENER.set(lambda event, *args: events.append((event, *args)))
            self.addCleanup(RESULT_LISTENER.reset, token)
            with mock.patch.object(pdfmd, "which", return_value=sys.executable), \
                    mock.patch("pdfmd_engines.tools.pandoc_run",
                               side_effect=subprocess.TimeoutExpired("pandoc", 1)) as probe, \
                    mock.patch.object(route, "office_module", return_value=None), \
                    mock.patch.object(route, "office_options", return_value={}), \
                    mock.patch("pdfmd_config.project_styles.template_path_allowed") as checked:
                with route.office_reference_document(document, [], [], "docx", root / "out.docx",
                                                     ["--defaults=style"], ["officeref"], print) as args:
                    self.assertEqual(args, [])
                self.assertIn("--dump-args", probe.call_args.args[0])
                checked.assert_called_once_with(document, root / "reference.docx", explicit=True)
            self.assertEqual([fields[:2] for event, *fields in events if event == "diagnostic"],
                             [["note", "office-defaults-timeout"]])

    def test_timed_out_template_preflight_reports_a_note_and_preserves_conversion(self):
        from contextlib import nullcontext

        from pdfmd_base import RESULT_LISTENER
        from pdfmd_build import _convert_one

        with tempfile.TemporaryDirectory() as folder:
            document = Path(folder) / "doc.md"
            done = object()
            events = []
            token = RESULT_LISTENER.set(lambda event, *args: events.append((event, *args)))
            self.addCleanup(RESULT_LISTENER.reset, token)
            with mock.patch("pdfmd_config.pandoc_defaults.pandoc_run",
                            side_effect=subprocess.TimeoutExpired("pandoc", 1)) as probe, \
                    mock.patch.object(pdfmd, "embedded_resources", return_value=nullcontext()), \
                    mock.patch.object(pdfmd, "deferred", return_value=mock.Mock(return_value=done)):
                result = _convert_one(document, None, False, None, [], [], None,
                                      ["--defaults=missing.yaml"], target_format="docx")
            self.assertIs(result, done)
            self.assertIn("--print-default-data-file", probe.call_args.args[0])
            self.assertEqual([fields[:2] for event, *fields in events if event == "diagnostic"],
                             [["note", "office-defaults-timeout"]])


class Units(unittest.TestCase):
    def test_lengths(self):
        self.assertEqual(length_to_twips("1in"), 1440)
        self.assertEqual(length_to_twips("2.54cm"), 1440)
        self.assertEqual(length_to_twips("72pt"), 1440)
        self.assertEqual(length_to_twips("25.4mm"), 1440)
        self.assertEqual(length_to_twips(1), 1440)
        self.assertIsNone(length_to_twips("wide"))
        self.assertIsNone(length_to_twips(True))

    def test_paper(self):
        self.assertEqual(parse_paper("A4"), ((11906, 16838), False))
        self.assertEqual(parse_paper("a4paper"), ((11906, 16838), False))
        self.assertEqual(parse_paper(["letterpaper", "landscape"]), ((12240, 15840), True))
        self.assertEqual(parse_paper("us-legal")[0], (12240, 20160))
        self.assertEqual(parse_paper("nonsense"), (None, False))

    def test_geometry_spellings(self):
        sides = lambda value: parse_geometry(value)["margins"]
        self.assertEqual(sides("margin=1in"), {"top": 1440, "bottom": 1440, "left": 1440, "right": 1440})
        self.assertEqual(sides(["top=1in", "bottom=1.17in", "left=2cm", "right=2cm"])["bottom"], 1685)
        self.assertEqual(sides("left=3cm,right=1cm")["left"], 1701)
        self.assertEqual(sides({"left": "3cm"}), {"left": 1701})
        self.assertEqual(sides("hmargin=1in,vmargin=2in"), {"left": 1440, "right": 1440, "top": 2880, "bottom": 2880})
        self.assertEqual(sides("margin=1in,top=2in")["top"], 2880)
        got = parse_geometry("a5paper,landscape,margin=1cm")
        self.assertEqual((got["paper"], got["landscape"]), ((8391, 11906), True))
        self.assertEqual(parse_geometry("paperwidth=6in,paperheight=9in")["paper"], (8640, 12960))
        self.assertEqual(sides("includehead,showframe"), {})

    def test_fonts_are_mapped_to_ones_word_has(self):
        self.assertEqual(office_font("STIX Two Text")[0], "Times New Roman")
        self.assertEqual(office_font("Monaspace Neon")[0], "Consolas")
        self.assertEqual(office_font("JetBrains Mono")[0], "Consolas")
        self.assertEqual(office_font("STIX Two Text", policy="exact"), ("STIX Two Text", None))
        self.assertEqual(office_font("Arial"), ("Arial", None))
        name, note = office_font("Zapfino")
        self.assertEqual(name, "Zapfino")
        self.assertIn("substitute", note)

    def test_spec_reads_pandoc_metadata(self):
        spec = spec_from_metadata({"papersize": "a4", "geometry": ["top=1in", "left=2cm"], "fontsize": "11pt",
                                   "mainfont": "STIX Two Text", "lang": "en-GB", "indent": True, "linestretch": 1.15,
                                   "classoption": ["landscape"]})
        self.assertEqual(spec.paper, (11906, 16838))
        self.assertTrue(spec.landscape)
        self.assertEqual((spec.size, spec.main, spec.lang, spec.indent, spec.stretch), (11.0, "Times New Roman", "en-GB", True, 1.15))
        self.assertEqual(spec.page_size(), (16838, 11906))
        self.assertEqual(spec_from_metadata({"margin": "2cm"}).margins["top"], 1134)
        self.assertEqual(spec_from_metadata({"pagesize": "a5"}).paper, (8391, 11906))
        self.assertTrue(spec_from_metadata({}).empty())
        # the office: block wins key by key
        self.assertEqual(spec_from_metadata({"papersize": "a4"}, {"papersize": "letter"}).paper, (12240, 15840))


class ReplacementXML(unittest.TestCase):
    def test_metadata_is_safe_in_both_attribute_quote_styles(self):
        from pdfmd_office.replacements import finish_replacements

        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "document.docx"
            with zipfile.ZipFile(path, "w") as archive:
                archive.writestr("word/header1.xml", '<root><old/></root>')
            value = "Arts \"A\" & 'Design' <B>"
            replacement = "<new double=\"$course$\" single='$course$'/>"
            self.assertTrue(finish_replacements(path, {"<old/>": replacement},
                                                {"course": value}, writer="docx"))
            with zipfile.ZipFile(path) as archive:
                node = ElementTree.fromstring(archive.read("word/header1.xml"))[0]
            self.assertEqual(node.attrib, {"double": value, "single": value})


@unittest.skipUnless(PANDOC, "needs Pandoc")
class Patching(unittest.TestCase):
    def parts(self, data: bytes) -> dict[str, str]:
        archive = zipfile.ZipFile(io.BytesIO(data))
        return {name: archive.read(name).decode("utf-8") for name in archive.namelist() if name.endswith(".xml")}

    def test_docx_parts_stay_well_formed_and_carry_the_settings(self):
        spec = spec_from_metadata({"papersize": "a4", "geometry": "margin=2cm", "mainfont": "STIX Two Text",
                                   "monofont": "JetBrains Mono", "fontsize": "10pt", "lang": "en-GB",
                                   "indent": True, "linestretch": 1.5})
        data = patch_reference("docx", docx.default_reference(), spec, True)
        parts = self.parts(data)
        for name, text in parts.items():
            ElementTree.fromstring(text)            # raises if broken
        self.assertIn('<w:pgSz w:w="11906" w:h="16838"/>', parts["word/document.xml"])
        self.assertIn('w:top="1134"', parts["word/document.xml"])
        styles = parts["word/styles.xml"]
        self.assertIn('w:ascii="Times New Roman"', styles)
        self.assertNotIn("asciiTheme", re.search(r'w:styleId="Heading1".*?</w:style>', styles, re.S).group(0))
        self.assertIn('<w:sz w:val="20"/>', re.search(r"<w:docDefaults>.*?</w:docDefaults>", styles, re.S).group(0))
        self.assertIn('w:val="en-GB"', styles)
        self.assertIn('w:line="360"', styles)
        self.assertIn('w:ascii="Consolas"', re.search(r'w:styleId="VerbatimChar".*?</w:style>', styles, re.S).group(0))
        self.assertIn("w:firstLine=\"360\"", styles)

    def test_headings_follow_the_size_and_children_stay_in_schema_order(self):
        data = patch_reference("docx", docx.default_reference(), spec_from_metadata({"fontsize": "10pt"}), True)
        styles = self.parts(data)["word/styles.xml"]
        heading = re.search(r'w:styleId="Heading1".*?</w:style>', styles, re.S).group(0)
        self.assertIn('<w:sz w:val="24"/>', heading)                      # 10 pt x 1.2
        rpr = re.search(r"<w:rPr>(.*?)</w:rPr>", heading, re.S).group(1)
        tags = re.findall(r"<w:(\w+)", rpr)
        self.assertEqual(tags, sorted(tags, key=docx.RPR_ORDER.index))

    def test_a_templates_namespaces_survive(self):
        # Word's own files declare mc:Ignorable prefixes; text editing leaves them alone
        reference = docx.default_reference()
        archive = zipfile.ZipFile(io.BytesIO(reference))
        out = io.BytesIO()
        with zipfile.ZipFile(out, "w") as target:
            for item in archive.infolist():
                content = archive.read(item.filename)
                if item.filename == "word/document.xml":
                    content = content.replace(b"<w:document ", b'<w:document xmlns:w14="http://schemas.microsoft.com/office/word/2010/wordml" mc:Ignorable="w14" xmlns:mc="http://schemas.openxmlformats.org/markup-compatibility/2006" ', 1)
                target.writestr(item, content)
        patched = patch_reference("docx", out.getvalue(), spec_from_metadata({"papersize": "a4"}), False)
        self.assertIn('mc:Ignorable="w14"', self.parts(patched)["word/document.xml"])

    def test_a_dotx_becomes_a_document(self):
        reference = docx.default_reference()
        archive = zipfile.ZipFile(io.BytesIO(reference))
        out = io.BytesIO()
        with zipfile.ZipFile(out, "w") as target:
            for item in archive.infolist():
                content = archive.read(item.filename)
                if item.filename == "[Content_Types].xml":
                    content = content.replace(b"document.main+xml", b"template.main+xml")
                target.writestr(item, content)
        patched = self.parts(patch_reference("docx", out.getvalue(), OfficeSpec(), False))
        self.assertIn("document.main+xml", patched["[Content_Types].xml"])

    def test_a_replace_key_with_markup_is_xml_for_xml_and_booktabs_style_is_made(self):
        reference = docx.default_reference()
        archive = zipfile.ZipFile(io.BytesIO(reference))
        out = io.BytesIO()
        with zipfile.ZipFile(out, "w") as target:
            for item in archive.infolist():
                target.writestr(item, archive.read(item.filename))
            target.writestr("word/footer1.xml", '<w:ftr><w:r><w:rPr><w:color w:val="000000"/></w:rPr><w:t>A &amp; B</w:t></w:r></w:ftr>')
        spec = spec_from_metadata({}, {"replace": {'<w:color w:val="000000"/>': '<w:color w:val="FFFFFF"/>', "A &amp; B": "C < D"}})
        patched = patch_reference("docx", out.getvalue(), spec, False)
        footer = self.parts(patched)["word/footer1.xml"]
        self.assertIn('<w:color w:val="FFFFFF"/>', footer)
        self.assertIn("C &lt; D", footer)
        styles = self.parts(patched)["word/styles.xml"]
        for style in ("PdfmdBooktabs", "PdfmdGrid", "PdfmdSmall"):
            self.assertIn(f'w:styleId="{style}"', styles)

    def test_media_are_replaced_and_figure_paragraphs_are_centred_and_unindented(self):
        reference = docx.default_reference()
        picture = zipfile.ZipFile(io.BytesIO(reference)).namelist()
        spec = spec_from_metadata({})
        spec.media = {"word/theme/theme1.xml": b"<replaced/>"}
        out = patch_reference("docx", reference, spec, False)
        self.assertEqual(zipfile.ZipFile(io.BytesIO(out)).read("word/theme/theme1.xml"), b"<replaced/>")
        styles = self.parts(out)["word/styles.xml"]
        figure = re.search(r'w:styleId="CaptionedFigure".*?</w:style>', styles, re.S).group(0)
        self.assertIn('w:firstLine="0"', figure)
        self.assertIn('w:val="center"', figure)
        self.assertIn("PdfmdCentered", styles)
        self.assertTrue(picture)

    def test_odt_page_and_fonts(self):
        data = subprocess.run(["pandoc", "--print-default-data-file", "reference.odt"], capture_output=True).stdout
        spec = spec_from_metadata({"papersize": "a4", "geometry": "margin=2cm", "mainfont": "Arial", "fontsize": "14pt",
                                   "monofont": "Courier New"})
        styles = self.parts(patch_reference("odt", data, spec, True))["styles.xml"]
        ElementTree.fromstring(styles)
        self.assertIn('fo:page-width="8.2681in"', styles)
        self.assertIn('fo:margin-left="0.7875in"', styles)
        self.assertIn('fo:font-size="14pt"', re.search(r'<style:default-style style:family="paragraph">.*?</style:default-style>', styles, re.S).group(0))


@unittest.skipUnless(PANDOC, "needs Pandoc")
class Discovery(unittest.TestCase):
    def setUp(self):
        self._directory = tempfile.TemporaryDirectory()
        self.addCleanup(self._directory.cleanup)
        self.root = Path(self._directory.name)
        (self.root / "doc.md").write_text("---\ntitle: T\npapersize: a4\n---\n\nText.\n", encoding="utf-8")
        self.reference = docx.default_reference()

    def build(self, *arguments, name="doc.md", cwd=None):
        environment = {**os.environ, "PDFMD_CONFIG": "", "XDG_CONFIG_HOME": str(self.root / "cfg"), "APPDATA": str(self.root / "cfg")}
        return subprocess.run([sys.executable, str(ROOT / "pdfmd.py"), name, *arguments], cwd=cwd or self.root,
                              env=environment, capture_output=True, text=True, encoding="utf-8")

    def page(self, path: Path) -> str:
        document = zipfile.ZipFile(path).read("word/document.xml").decode()
        return re.search(r"<w:pgSz[^>]*/>", document).group(0)

    def replacement_reference(self):
        """A real reference document with a running header and footer."""
        with zipfile.ZipFile(io.BytesIO(self.reference)) as source:
            entries = {name: source.read(name) for name in source.namelist()}
        namespace = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
        for kind in ("header", "footer"):
            tag = "hdr" if kind == "header" else "ftr"
            entries[f"word/{kind}1.xml"] = (
                f'<w:{tag} xmlns:w="{namespace}"><w:p><w:r><w:t>KICKER</w:t></w:r></w:p>'
                f'<w:p><w:r><w:t>LITERAL</w:t></w:r></w:p>'
                f'<w:p><w:fldSimple w:instr="PAGE"/></w:p></w:{tag}>').encode()
            entries["word/_rels/document.xml.rels"] = entries["word/_rels/document.xml.rels"].replace(
                b"</Relationships>",
                (f'<Relationship Id="pdfmd{kind}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/{kind}" '
                 f'Target="{kind}1.xml"/></Relationships>').encode())
            entries["[Content_Types].xml"] = entries["[Content_Types].xml"].replace(
                b"</Types>", (f'<Override PartName="/word/{kind}1.xml" '
                              f'ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.{kind}+xml"/></Types>').encode())
        entries["word/document.xml"] = entries["word/document.xml"].replace(
            b"<w:sectPr>", b'<w:sectPr><w:headerReference w:type="default" r:id="pdfmdheader"/>'
            b'<w:footerReference w:type="default" r:id="pdfmdfooter"/>')
        with zipfile.ZipFile(self.root / "reference.docx", "w") as target:
            for name, data in entries.items():
                target.writestr(name, data)

    def test_failed_rewrite_leaves_the_previous_word_archive_whole(self):
        self.replacement_reference()
        output = self.root / "doc.docx"
        result = self.build("-o", output.name)
        self.assertEqual(result.returncode, 0, result.stderr)
        with zipfile.ZipFile(output) as archive:
            self.assertIn(b'w:instr="PAGE"', archive.read("word/footer1.xml"))
        previous = output.read_bytes()
        (self.root / "fail.lua").write_text('error("deliberate filter failure")\n', encoding="utf-8")
        result = self.build("-o", output.name, "--rewrite", "--no-page-numbers", "--lua-filter=fail.lua")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("deliberate filter failure", result.stdout + result.stderr)
        self.assertTrue(output.read_bytes() == previous, "the failed rebuild modified the previous Word archive")
        result = self.build("-o", output.name, "--rewrite", "--no-page-numbers")
        self.assertEqual(result.returncode, 0, result.stderr)
        with zipfile.ZipFile(output) as archive:
            self.assertNotIn(b'w:instr="PAGE"', archive.read("word/footer1.xml"))

    def test_zero_exit_without_a_completed_word_writer_keeps_the_archive(self):
        self.replacement_reference()
        output = self.root / "doc.docx"
        result = self.build("-o", output.name)
        self.assertEqual(result.returncode, 0, result.stderr)
        previous = output.read_bytes()
        with zipfile.ZipFile(output) as archive:
            self.assertIn(b'w:instr="PAGE"', archive.read("word/footer1.xml"))
        for stop in ("collect", "final"):
            with self.subTest(stop=stop):
                output.write_bytes(previous)
                (self.root / "early.lua").write_text(
                    'function Pandoc(doc)\n'
                    '  local mode = tostring(PANDOC_WRITER_OPTIONS.variables["pdfmd-office-mode"] or "")\n'
                    f'  if (mode == "collect") == {str(stop == "collect").lower()} then os.exit(0) end\n'
                    'end\n', encoding="utf-8")
                result = self.build("-o", output.name, "--rewrite", "--no-page-numbers", "--lua-filter=early.lua")
                self.assertTrue(output.read_bytes() == previous, "an unfinished writer modified the previous archive")
                self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
                diagnostic = "Office collect pass did not write its report" if stop == "collect" else "Office writer did not write an archive"
                self.assertIn(diagnostic, result.stderr)

    def test_header_replacements_use_built_metadata_and_keep_literal_values(self):
        self.replacement_reference()
        for origin in ("front", "file", "profile", "off"):
            with self.subTest(origin=origin):
                metadata = 'course: "A & B < C > D"\nterm: ""\n'
                front = metadata if origin in ("front", "off") else ""
                arguments = []
                if origin == "file":
                    (self.root / "values.yaml").write_text(metadata, encoding="utf-8")
                    arguments = ["-y", "values.yaml"]
                if origin == "profile":
                    arguments = ["--allow-document-limits", "tool-paths"]
                    front = 'course: Old\nterm: Old\n'
                    (self.root / "profile.lua").write_text(
                        'return {pandoc = function(doc) doc.meta.course = "A & B < C > D"; '
                        'doc.meta.term = ""; return doc end}', encoding="utf-8")
                office = '    replace: {KICKER: "  $course$   $term$ $absent$ $$  ", LITERAL: "  Literal & text  "}\n'
                if origin == "profile":
                    office += '    profile: profile.lua\n'
                elif origin == "off":
                    office += '    latex: off\n'
                (self.root / "doc.md").write_text('---\n' + front + 'pdfmd-options:\n  office:\n' + office + '---\n\nText.\n', encoding="utf-8")
                result = self.build("-o", "doc.docx", "--rewrite", *arguments)
                self.assertEqual(result.returncode, 0, result.stderr)
                with zipfile.ZipFile(self.root / "doc.docx") as archive:
                    for kind in ("header", "footer"):
                        xml = archive.read(f"word/{kind}1.xml").decode()
                        tree = ElementTree.fromstring(xml)
                        texts = list(tree.iter("{http://schemas.openxmlformats.org/wordprocessingml/2006/main}t"))
                        self.assertEqual(texts[0].text, "A & B < C > D $")
                        self.assertEqual(texts[1].text, "  Literal & text  ")
                        self.assertNotIn("$course$", xml)

    def test_odt_header_replacements_use_the_profile_metadata(self):
        data = docx.default_reference("odt")
        with zipfile.ZipFile(io.BytesIO(data)) as source:
            entries = {name: source.read(name) for name in source.namelist()}
        styles = entries["styles.xml"].decode()
        styles = re.sub(r"(<style:master-page[ >][^>]*>)",
                        r"\1<style:header><text:p>KICKER</text:p></style:header>", styles, count=1)
        self.assertIn("KICKER", styles)
        entries["styles.xml"] = styles.encode()
        with zipfile.ZipFile(self.root / "reference.odt", "w") as target:
            for name, content in entries.items():
                target.writestr(name, content)
        (self.root / "profile.lua").write_text(
            'return {pandoc = function(doc) doc.meta.course = "Built & course"; return doc end}', encoding="utf-8")
        (self.root / "doc.md").write_text(
            '---\ncourse: Old\npdfmd-options:\n  office:\n    profile: profile.lua\n'
            '    replace: {KICKER: "$course$ $absent$ $$"}\n---\n\nText.\n', encoding="utf-8")
        result = self.build("-o", "doc.odt", "--allow-document-limits", "tool-paths")
        self.assertEqual(result.returncode, 0, result.stderr)
        with zipfile.ZipFile(self.root / "doc.odt") as archive:
            styles = archive.read("styles.xml").decode()
            ElementTree.fromstring(styles)
            self.assertIn("Built &amp; course $", styles)
            self.assertNotIn("KICKER", styles)

    def test_metadata_sets_the_page_without_a_reference_document(self):
        self.assertEqual(self.build("-o", "doc.docx").returncode, 0)
        self.assertIn('w:w="11906"', self.page(self.root / "doc.docx"))

    def test_a_reference_document_beside_the_source_wins_over_the_metadata(self):
        (self.root / "reference.docx").write_bytes(patch_reference("docx", self.reference, spec_from_metadata({"papersize": "legal"}), False))
        result = self.build("-o", "doc.docx", "-v")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('w:h="20160"', self.page(self.root / "doc.docx"))     # the template's legal, not the metadata's a4
        self.assertIn("reference.docx", result.stdout)

    def test_the_office_block_changes_a_template_key_by_key(self):
        (self.root / "reference.docx").write_bytes(patch_reference("docx", self.reference, spec_from_metadata({"papersize": "legal"}), False))
        (self.root / "doc.md").write_text("---\ntitle: T\npdfmd-options:\n  office: {papersize: a5}\n---\n\nText.\n", encoding="utf-8")
        self.assertEqual(self.build("-o", "doc.docx").returncode, 0)
        self.assertIn('w:w="8391"', self.page(self.root / "doc.docx"))

    def test_a_document_named_reference_does_not_use_its_own_output(self):
        (self.root / "reference.md").write_text("---\ntitle: T\n---\n\nText.\n", encoding="utf-8")
        self.assertEqual(self.build("-o", "reference.docx", name="reference.md").returncode, 0)
        self.assertEqual(self.build("-o", "reference.docx", name="reference.md").returncode, 0)   # again: its own output is no template

    def test_name_reference_and_metadata_folder_and_dotx(self):
        folder = self.root / "metadata"
        folder.mkdir()
        (folder / "doc-reference.dotx").write_bytes(patch_reference("docx", self.reference, spec_from_metadata({"papersize": "a3"}), False))
        self.assertEqual(self.build("-o", "doc.docx").returncode, 0)
        self.assertIn('w:w="16838"', self.page(self.root / "doc.docx"))

    def test_no_auto_switches_discovery_and_style_off(self):
        (self.root / "reference.docx").write_bytes(patch_reference("docx", self.reference, spec_from_metadata({"papersize": "legal"}), False))
        self.assertEqual(self.build("-o", "doc.docx", "--no-auto", "officeref").returncode, 0)
        self.assertIn('w:w="11906"', self.page(self.root / "doc.docx"))
        self.assertEqual(self.build("-o", "plain.docx", "--no-auto", "officeref", "officestyle").returncode, 0)
        self.assertNotIn("pgSz", zipfile.ZipFile(self.root / "plain.docx").read("word/document.xml").decode())

    def test_a_pandoc_reference_doc_option_is_left_alone(self):
        (self.root / "mine.docx").write_bytes(patch_reference("docx", self.reference, spec_from_metadata({"papersize": "a3"}), False))
        self.assertEqual(self.build("-o", "doc.docx", "--reference-doc", "mine.docx").returncode, 0)
        self.assertIn('w:w="16838"', self.page(self.root / "doc.docx"))

    def test_other_targets_are_untouched(self):
        self.assertEqual(self.build("-o", "doc.html").returncode, 0)
        self.assertEqual(self.build("-o", "doc.odt").returncode, 0)
        # the page stays A4, however the writer spells it: Pandoc's own `8.2681in`, LibreOffice's `21.001cm` (the default .odt
        # route since v3.33.180 is Word -> LibreOffice where LibreOffice is installed)
        styles = zipfile.ZipFile(self.root / "doc.odt").read("styles.xml").decode()
        width = re.search(r'fo:page-width="([0-9.]+)(in|cm|mm|pt)"', styles)
        self.assertIsNotNone(width, "a page width in styles.xml")
        inches = float(width.group(1)) / {"in": 1, "cm": 2.54, "mm": 25.4, "pt": 72}[width.group(2)]
        self.assertAlmostEqual(inches, 8.2681, delta=0.01)

    def test_init_reference_writes_and_never_overwrites(self):
        self.assertEqual(self.build("--init-reference", name="--version").returncode, 0) if False else None
        done = subprocess.run([sys.executable, str(ROOT / "pdfmd.py"), "--init-reference"], cwd=self.root,
                              capture_output=True, text=True, encoding="utf-8", env={**os.environ, "PDFMD_CONFIG": ""})
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertTrue((self.root / "reference.docx").is_file())
        marker = (self.root / "reference.docx").read_bytes()
        again = subprocess.run([sys.executable, str(ROOT / "pdfmd.py"), "--init-reference"], cwd=self.root,
                               capture_output=True, text=True, encoding="utf-8", env={**os.environ, "PDFMD_CONFIG": ""})
        self.assertIn("left alone", again.stdout)
        self.assertEqual((self.root / "reference.docx").read_bytes(), marker)

    def test_report_mode_and_batch_mode_get_it_too(self):
        (self.root / "book").mkdir()
        (self.root / "book" / "a.md").write_text("# A\n\nText.\n", encoding="utf-8")
        (self.root / "book" / "b.md").write_text("# B\n\nText.\n", encoding="utf-8")
        (self.root / "book" / "metadata.yaml").write_text("papersize: a4\n", encoding="utf-8")
        done = self.build("book", "-r", "-o", "book.docx")
        self.assertEqual(done.returncode, 0, done.stderr + done.stdout)
        self.assertIn('w:w="11906"', self.page(self.root / "book.docx"))
        done = self.build("-b", "--to", "docx", "-o", "out", name="book")
        self.assertEqual(done.returncode, 0, done.stderr + done.stdout)
        self.assertIn('w:w="11906"', self.page(self.root / "out" / "a.docx"))


@unittest.skipUnless(PANDOC and SOFFICE and shutil.which("pdfinfo"), "needs Pandoc, LibreOffice and pdfinfo")
@unittest.skipIf(os.environ.get("CODEX_SANDBOX"), "LibreOffice crashes under the Codex sandbox")
class Rendered(unittest.TestCase):
    """LibreOffice stands in for Word: the page it prints is the page the file asked for."""

    def test_pages_come_out_the_size_asked_for(self):
        cases = {"a4": (595.3, 841.9), "letter": (612, 792), "legal": (612, 1008), "a5": (419.5, 595.3)}
        with tempfile.TemporaryDirectory() as directory:
            for name, (width, height) in cases.items():
                folder = Path(directory) / name
                folder.mkdir()
                (folder / "doc.md").write_text(f"---\ntitle: T\npapersize: {name}\n---\n\nText.\n", encoding="utf-8")
                subprocess.run([sys.executable, str(ROOT / "pdfmd.py"), "doc.md", "-o", "doc.docx"], cwd=folder,
                               capture_output=True, env={**os.environ, "PDFMD_CONFIG": ""})
                subprocess.run([SOFFICE, "--headless", "--convert-to", "pdf", "--outdir", str(folder), str(folder / "doc.docx")],
                               capture_output=True)
                info = subprocess.run(["pdfinfo", str(folder / "doc.pdf")], capture_output=True, text=True, encoding="utf-8", errors="replace").stdout
                found = re.search(r"Page size:\s+([\d.]+) x ([\d.]+)", info)
                self.assertAlmostEqual(float(found.group(1)), width, delta=1.5, msg=name)
                self.assertAlmostEqual(float(found.group(2)), height, delta=1.5, msg=name)


if __name__ == "__main__":
    unittest.main()


STYLES = ('<w:styles xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
          '<w:style w:type="paragraph" w:default="1" w:styleId="Normal"><w:name w:val="Normal"/></w:style>'
          '<w:style w:type="paragraph" w:styleId="Heading1"><w:name w:val="heading 1"/><w:basedOn w:val="Normal"/>'
          '<w:pPr><w:keepNext/><w:spacing w:before="480"/><w:outlineLvl w:val="0"/></w:pPr><w:rPr><w:b/><w:sz w:val="48"/></w:rPr></w:style>'
          '<w:style w:type="paragraph" w:customStyle="1" w:styleId="LRH1"><w:name w:val="LR H1"/><w:basedOn w:val="Heading1"/>'
          '<w:pPr><w:spacing w:before="0" w:after="0"/><w:jc w:val="both"/></w:pPr><w:rPr><w:sz w:val="24"/></w:rPr></w:style>'
          '<w:style w:type="paragraph" w:customStyle="1" w:styleId="LRNormal"><w:name w:val="LR Normal"/><w:basedOn w:val="Normal"/>'
          '<w:pPr><w:ind w:firstLine="720"/></w:pPr></w:style>'
          '</w:styles>')


class StyleAliases(unittest.TestCase):
    def test_a_source_based_on_its_target_adds_to_it(self):
        out = docx.alias_styles(STYLES, {"Heading1": "LRH1"})
        block = re.search(r'w:styleId="Heading1".*?</w:style>', out, re.S).group(0)
        self.assertIn('<w:keepNext/>', block)                    # kept
        self.assertIn('w:before="0" w:after="0"', block)         # the source's spacing
        self.assertIn('<w:sz w:val="24"/>', block)
        self.assertIn("<w:b/>", block)                           # the target's own bold stays
        self.assertIn('<w:outlineLvl w:val="0"/>', block)        # still a level-1 heading
        self.assertNotIn('basedOn w:val="Heading1"', block)      # no loop onto itself

    def test_any_other_source_replaces_the_look_and_a_missing_style_is_made(self):
        out = docx.alias_styles(STYLES, {"BodyText": "LRNormal", "Compact": "Normal"})
        body = re.search(r'w:styleId="BodyText".*?</w:style>', out, re.S).group(0)
        self.assertIn('<w:name w:val="Body Text"/>', body)
        self.assertIn('w:firstLine="720"', body)
        self.assertIn('w:styleId="Compact"', out)
        ElementTree.fromstring(out)

    def test_title_page_and_replace_reach_the_package(self):
        spec = spec_from_metadata({}, {"title-page": True, "replace": {"KICKER": "Course & Report"}})
        self.assertTrue(spec.title_page)
        document = ('<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>'
                    '<w:sectPr><w:headerReference w:type="default" r:id="x"/><w:pgSz w:w="1" w:h="2"/></w:sectPr></w:body></w:document>')
        patched = docx.patch_document(document, spec)
        self.assertLess(patched.index("pgSz"), patched.index("titlePg"))


@unittest.skipUnless(PANDOC and shutil.which("kpsewhich"), "needs Pandoc and kpsewhich")
class PackageDefaults(unittest.TestCase):
    def test_a_package_ships_its_word_support_beside_its_sty(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            package = root / "tex" / "mypkg"
            (package / "office").mkdir(parents=True)
            (package / "mypkg.sty").write_text("\\ProvidesPackage{mypkg}\n", encoding="utf-8")
            reference = zipfile.ZipFile(io.BytesIO(docx.default_reference()))
            out = io.BytesIO()
            with zipfile.ZipFile(out, "w") as target:
                for item in reference.infolist():
                    content = reference.read(item.filename)
                    if item.filename == "word/styles.xml":
                        content = content.replace(b"</w:styles>", b'<w:style w:type="paragraph" w:customStyle="1" w:styleId="MyH">'
                                                  b'<w:name w:val="My H"/><w:basedOn w:val="Normal"/><w:rPr><w:color w:val="FF0000"/>'
                                                  b'</w:rPr></w:style></w:styles>')
                    target.writestr(item, content)
            (package / "office" / "mypkg-reference.docx").write_bytes(out.getvalue())
            (package / "office" / "mypkg-office.yaml").write_text(
                "styles: {Heading1: MyH}\nby-option:\n  fancy: {title-page: true}\n", encoding="utf-8")
            work = root / "doc"
            work.mkdir()
            (work / "preamble.tex").write_text("\\usepackage[fancy]{mypkg}\n", encoding="utf-8")
            (work / "d.md").write_text("---\ntitle: T\n---\n\n# Head\n\nText.\n", encoding="utf-8")
            environment = {**os.environ, "PDFMD_CONFIG": "", "TEXINPUTS": f"{root / 'tex'}//{os.pathsep}"}
            done = subprocess.run([sys.executable, str(ROOT / "pdfmd.py"), "d.md", "-o", "d.docx", "-v"], cwd=work,
                                  capture_output=True, text=True, encoding="utf-8", env=environment)
            self.assertEqual(done.returncode, 0, done.stderr)
            self.assertIn("shipped with the mypkg package", done.stdout)
            with zipfile.ZipFile(work / "d.docx") as archive:             # (closed: Windows cannot remove a folder with an open file in it)
                styles = archive.read("word/styles.xml").decode()
                heading = re.search(r'w:styleId="Heading1".*?</w:style>', styles, re.S).group(0)
                self.assertIn('w:val="FF0000"', heading)                   # Heading 1 looks like the package's MyH
                self.assertRegex(archive.read("word/document.xml").decode(), r"<w:titlePg\s*/>")   # by-option: fancy


@unittest.skipUnless(PANDOC and shutil.which("kpsewhich"), "needs Pandoc and kpsewhich")
class PackageHelper(unittest.TestCase):
    """`<package>-pdfmd.yaml` beside a package's .sty (or in its `pdfmd/` folder): the front-matter keys it
    fills and the defaults of its Word output."""

    def build(self, place: str, helper: str, front: str = "title: T\nmykey: Seven\n", extra: dict | None = None):
        directory = tempfile.mkdtemp(prefix="pdfmd-helper-")
        self.addCleanup(shutil.rmtree, directory, True)
        root = Path(directory)
        package = root / "tex" / "mypkg"
        (package / place).mkdir(parents=True, exist_ok=True)
        (package / "mypkg.sty").write_text("\\ProvidesPackage{mypkg}\n", encoding="utf-8")
        if helper:
            (package / place / ("mypkg-pdfmd.yaml" if place != "pdfmd" else "pdfmd.yaml")).write_text(helper, encoding="utf-8")
        for name, content in (extra or {}).items():
            (package / name).parent.mkdir(parents=True, exist_ok=True)
            (package / name).write_text(content, encoding="utf-8")
        work = root / "doc"
        work.mkdir()
        (work / "preamble.tex").write_text("\\usepackage{mypkg}\n\\newcommand{\\MyKey}{none}\n", encoding="utf-8")
        (work / "d.md").write_text(f"---\n{front}---\n\nText.\n", encoding="utf-8")
        environment = {**os.environ, "PDFMD_CONFIG": "", "TEXINPUTS": f"{root / 'tex'}//{os.pathsep}"}
        done = subprocess.run([sys.executable, str(ROOT / "pdfmd.py"), "d.md", "--to", "latex", "-o", "d.tex", "--no-stamp",
                               "--no-backup"], cwd=work, capture_output=True, text=True, encoding="utf-8", env=environment)
        self.assertEqual(done.returncode, 0, done.stderr)
        return (work / "d.tex").read_text(encoding="utf-8")

    def test_a_package_names_the_front_matter_keys_it_wants(self):
        tex = self.build("", "latex-keys:\n  mykey: MyKey\n  bad: 'not a macro!'\n")
        self.assertIn("\\renewcommand{\\MyKey}{Seven}", tex)

    def test_the_pdfmd_folder_is_the_other_place(self):
        tex = self.build("pdfmd", "latex-keys: {mykey: \\MyKey}\n")
        self.assertIn("\\renewcommand{\\MyKey}{Seven}", tex)

    def test_a_package_without_the_file_changes_nothing_and_pdfmd_has_no_keys_of_its_own(self):
        # until v3.28.37 `experiment:` etc. were a table in pdfmd; a package says its own keys now
        tex = self.build("", "", front="title: T\nmykey: Seven\nexperiment: Titration\n")
        self.assertNotIn("\\renewcommand{\\MyKey}", tex)
        self.assertNotIn("\\renewcommand{\\LabExperiment}", tex)

    def test_the_office_section_supplies_word_defaults(self):
        sys.path.insert(0, str(ROOT))
        directory = tempfile.mkdtemp(prefix="pdfmd-helper-")
        self.addCleanup(shutil.rmtree, directory, True)
        root = Path(directory)
        package = root / "tex" / "mypkg"
        (package / "pdfmd").mkdir(parents=True)
        (package / "mypkg.sty").write_text("\\ProvidesPackage{mypkg}\n", encoding="utf-8")
        (package / "pdfmd" / "mypkg-pdfmd.yaml").write_text(
            "office:\n  profile: mine.lua\n  title-page: false\n  by-option:\n    fancy: {title-page: true}\n", encoding="utf-8")
        (package / "pdfmd" / "mypkg-office.yaml").write_text("title-page: false\nfonts: Serif\n", encoding="utf-8")
        work = root / "doc"
        work.mkdir()
        (work / "preamble.tex").write_text("\\usepackage[fancy]{mypkg}\n", encoding="utf-8")
        (work / "d.md").write_text("---\ntitle: T\n---\n\nText.\n", encoding="utf-8")
        os.environ["TEXINPUTS"] = f"{root / 'tex'}//{os.pathsep}"
        self.addCleanup(os.environ.pop, "TEXINPUTS", None)
        options = pdfmd.office_options(work / "d.md", [])
        self.assertEqual(options["fonts"], "Serif")                   # <package>-office.yaml, beside the helper
        self.assertEqual(options["profile"], str((package / "pdfmd" / "mine.lua").resolve()))
        self.assertIs(options["title-page"], False)                   # the office yaml wins over the helper's section


@unittest.skipUnless(PANDOC and shutil.which("kpsewhich"), "needs Pandoc and kpsewhich")
class PackagePick(unittest.TestCase):
    """`pick:` of a package's office yaml: the variant the document's own preamble selects."""

    def options(self, preamble: str, yaml_text: str | None = None):
        sys.path.insert(0, str(ROOT))
        directory = tempfile.mkdtemp(prefix="pdfmd-pick-")
        self.addCleanup(shutil.rmtree, directory, True)
        root = Path(directory)
        package = root / "tex" / "mypkg"
        package.mkdir(parents=True)
        (package / "mypkg.sty").write_text("\\ProvidesPackage{mypkg}\n", encoding="utf-8")
        (package / "mypkg-office.yaml").write_text(yaml_text or (
            "pick:\n  default: dark\n  default-by-option: {warm: sepia}\n  from-preamble: '\\\\Scheme\\s*\\{(\\w+)\\}|scheme\\s*=\\s*(\\w+)'\n"
            "  variants:\n    dark: {replace: {A: B}}\n    sepia: {replace: {A: C}}\n    light: {fonts: Serif}\n"), encoding="utf-8")
        work = root / "doc"
        work.mkdir()
        (work / "preamble.tex").write_text(preamble, encoding="utf-8")
        (work / "d.md").write_text("---\ntitle: T\n---\n\nText.\n", encoding="utf-8")
        os.environ["TEXINPUTS"] = f"{root / 'tex'}//{os.pathsep}"
        self.addCleanup(os.environ.pop, "TEXINPUTS", None)
        return pdfmd.office_options(work / "d.md", [])

    def test_the_default_the_courses_default_and_the_preambles_last_choice(self):
        self.assertEqual(self.options("\\usepackage{mypkg}\n")["replace"], {"A": "B"})
        self.assertEqual(self.options("\\usepackage[warm]{mypkg}\n")["replace"], {"A": "C"})
        self.assertEqual(self.options("\\usepackage[warm]{mypkg}\n\\Scheme{dark}\n")["replace"], {"A": "B"})
        chosen = self.options("\\usepackage{mypkg}\n\\Scheme{dark}\n\\labsetup{x=1, scheme=light}\n")
        self.assertEqual(chosen["fonts"], "Serif")
        self.assertNotIn("replace", chosen)


class TypstOfficeGate(unittest.TestCase):
    def test_collection_and_final_pass_use_the_same_typst_project(self):
        from pdfmd_build import typst
        from pdfmd_office import build
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder).resolve()
            document = root / "doc.md"
            document.write_text("Text", encoding="utf-8")
            output = root / "out.pdf"
            args = build.OfficeArguments()
            args.context = {"target": "typst"}
            args.scratch = root
            args.filter_arguments = ["--lua-filter=office.lua"]
            (root / "wanted.json").write_text("[]", encoding="utf-8")
            command = ["pandoc", str(document), "--pdf-engine=typst", "-o", str(output)]
            with mock.patch.object(typst, "different_drive", return_value=True), \
                    typst.project(document, []) as project, mock.patch.object(build, "os", wraps=os) as system, \
                    mock.patch.object(build, "pandoc_run", return_value=subprocess.CompletedProcess([], 0)) as run:
                system.name = "nt"
                system.environ = {}
                build.build_office_pandoc(command, output, args, root, False)
                first, final = run.call_args_list
                self.assertIn(str(project.scratch / "pass1.typ"), first.args[0])
                self.assertEqual(final.args[0], command)
                for call in (first, final):
                    self.assertEqual(call.kwargs["env"]["TEMP"], str(project.scratch))

    def test_the_office_route_does_not_probe_typsts_version_again(self):
        from unittest import mock

        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            document = root / "doc.md"
            document.write_text("---\ntitle: T\n---\n\nText.\n", encoding="utf-8")
            with mock.patch.object(pdfmd, "typst_version", side_effect=AssertionError("redundant version probe")):
                with pdfmd.office_reference(document, [], [], "typst", root / "out.typ", [], None,
                                            lambda *args: None, force_filter=True) as arguments:
                    self.assertIn("pdfmd-office-typst-document=true", arguments.filter_arguments)


class UserTexTree(unittest.TestCase):
    """A package in the user's own TeX tree is installed software, not project content (3.34.499)."""

    def test_a_package_in_texmfhome_counts_as_installed_even_through_a_link(self):
        from unittest import mock

        from pdfmd_office.build import in_user_tex_tree

        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            tree = root / "texmf"
            (tree / "tex" / "latex").mkdir(parents=True)
            copied = tree / "tex" / "latex" / "copied" / "office"
            copied.mkdir(parents=True)
            (copied / "x-office.lua").write_text("return {}", encoding="utf-8")
            linked = root / "elsewhere" / "pkg" / "office"
            linked.mkdir(parents=True)
            (linked / "x-office.lua").write_text("return {}", encoding="utf-8")
            project = root / "project"
            project.mkdir()
            (project / "x-office.lua").write_text("return {}", encoding="utf-8")
            with mock.patch("pdfmd_tex.plots.user_tex_trees", return_value=(tree,)):
                self.assertTrue(in_user_tex_tree(copied / "x-office.lua"))
                self.assertFalse(in_user_tex_tree(linked / "x-office.lua"), "not linked yet")
                self.assertFalse(in_user_tex_tree(project / "x-office.lua"))
                try:
                    (tree / "tex" / "latex" / "pkg").symlink_to(root / "elsewhere" / "pkg", target_is_directory=True)
                except (OSError, NotImplementedError):
                    return                      # a platform without symbolic links: the copied case is covered above
                self.assertTrue(in_user_tex_tree(linked / "x-office.lua"), "linked by the user")
                self.assertFalse(in_user_tex_tree(project / "x-office.lua"), "a project file stays a project file")
                self.assertFalse(in_user_tex_tree(root / "elsewhere" / "other.lua"))
