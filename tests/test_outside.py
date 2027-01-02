"""Convert's files from outside the project: a stranger's Markdown reads no other file, and the server keeps what the page gives it."""

from __future__ import annotations

import base64
import gzip
import http.client
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import zipfile
from html import escape
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import isolation_support  # noqa: E402,F401  (the run's own cache, config and data folders: never the real ones)

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "lib")]

import pdfmd  # noqa: E402,F401  (binds the settings used by the archive reader)
from pdfmd_routing.outside import _equation, _Html, _joined, _Maker, _typst_is_text
from pdfmd_serve import Core
from pdfmd_serve.shell import Server

PANDOC = unittest.skipUnless(shutil.which("pandoc"), "needs Pandoc")
PNG = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8DwHwAFBQIAX8jx0gAAAABJRU5ErkJggg==")
SECRET = "CANARYTEXT"


def command(source, engine="", words=(), output=None, **more):
    return [sys.executable, str(ROOT / "pdfmd.py"), "--json", *words, "--out=" + str(output), str(source)]


class Folder(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.top = Path(tmp.name).resolve()

    def build(self, text, target="html", *more, pictures=()):
        """What a run on a stranger's file says and makes."""
        home, made = self.top / "in", self.top / "made"
        home.mkdir(exist_ok=True)
        made.mkdir(exist_ok=True)
        (home / "doc.md").write_text(text, encoding="utf-8")
        for name in pictures:
            (home / name).parent.mkdir(parents=True, exist_ok=True)
            (home / name).write_bytes(PNG)
        output, left = made / f"doc.{target}", made / "left.json"
        env = {**os.environ, "PDFMD_NO_PROMPT": "1", "PDFMD_CONFIG": "off", "PDFMD_OUTSIDE": str(left), "PDFMD_MDZ_HELD": str(home), "PDFMD_MDZ_FOREIGN": str(home)}
        done = subprocess.run([sys.executable, str(ROOT / "pdfmd.py"), "-t", target, *more, f"--out={output}", str(home / "doc.md")], env=env,
                              stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, encoding="utf-8", errors="replace")
        self.assertEqual(done.returncode, 0, done.stdout)
        self.said = done.stdout
        return output.read_text(encoding="utf-8"), json.loads(left.read_text(encoding="utf-8"))


class Cleaning(Folder):
    @PANDOC
    def test_no_way_to_another_file(self):
        away = self.top / "away"
        away.mkdir()
        for name, text in {"s.tex": SECRET, "s.txt": SECRET, "s.md": SECRET, "s.csv": f"a,b\n{SECRET},1\n", "s.html": f"<p>{SECRET}</p>", "s.css": f"/*{SECRET}*/",
                           "s.yaml": f"title: {SECRET}", "s.typ": SECRET, "s.latex": f"{SECRET} $body$", "s.bib": f"@book{{k, title={{{SECRET}}}, author={{A}}, year=2000}}"}.items():
            (away / name).write_text(text, encoding="utf-8")
        at = away.as_posix()
        (self.top / "in").mkdir()
        (self.top / "in" / "evil.csv").write_text("a\n1\n", encoding="utf-8")
        text = f"""---
title: A
bibliography: {at}/s.bib
template: {at}/s.latex
css: {at}/s.css
include-in-header: {at}/s.tex
header-includes: |
  \\input{{{at}/s.tex}}
metadata-files: [{at}/s.yaml]
pdfmd-options:
  yaml: {at}/s.yaml
  metadata: {at}/s.yaml
  template: {at}/s.latex
  css: {at}/s.css
---

[@k] $\\input{{{at}/s.tex}}$ and `\\input{{{at}/s.tex}}`{{=latex}} and $\\text{{\\input{{{at}/s.tex}}}}$ and $^^5cinput{{{at}/s.tex}}$

\\input{{{at}/s.tex}}

\\begin{{align}} a \\input{{{at}/s.tex}} \\end{{align}}

```{{=typst}}
#read("{at}/s.txt")
```

```{{.csv file="{at}/s.csv"}}
```

![t]({at}/s.csv) ![[{at}/s.md]] {{{{< include {at}/s.md >}}}}

<iframe src="{at}/s.html"></iframe>
<object data="{at}/s.html">x</object>
<link rel="stylesheet" href="{at}/s.css">

![p](../away/s.txt) ![q]({at}/s.txt)

end
"""
        for target in ("html", "latex", "typst"):
            with self.subTest(target):
                made, left = self.build(text, target)
                self.assertNotIn(SECRET, made)
                self.assertIn("end", made)
                self.assertNotIn("\\input{", made.replace("\\texttt{\\textbackslash input", "").replace("\\begin{verbatim}", "") if target == "latex" else "")
                self.assertNotIn("#read(", made if target == "typst" else "")
                for kind in ("missing", "formulas", "citations", "settings", "latex", "html"):
                    self.assertIn(kind, left)

    @PANDOC
    def test_formulas_hide_no_command(self):
        """Pandoc passes over a tag, a label, an array's columns and a definition: TeX does not."""
        (self.top / "s.tex").write_text(SECRET, encoding="utf-8")
        at = (self.top / "s.tex").as_posix()
        for formula in (rf"x\tag{{\input {at} }}", rf"x\label{{\input{{{at}}}}}", rf"\begin{{array}}{{>{{\input{{{at}}}}}l}}a\end{{array}}",
                        r"\begin{array}{m{\directlua{x}}}a\end{array}", rf"\newcommand{{\q}}{{\input{{{at}}}}}x", r"\def\q{y}x", r"x\csname input\endcsname",
                        r"\begin{filecontents}{q}x\end{filecontents}", rf"\text{{\input{{{at}}}}}", rf"x\\\input{{{at}}}"):
            with self.subTest(formula):
                made, left = self.build(f"A $$ {formula} $$ b\n", "latex")
                self.assertIn("formulas", left)
                self.assertNotRegex(made, r"\\(input|directlua|csname|begin\{filecontents)")
        made, left = self.build(rf"\begin{{equation}}x\tag{{\input {at} }}\end{{equation}}" + "\n", "latex")
        self.assertNotIn("\\input", made)
        self.assertTrue(left)

    @PANDOC
    def test_no_formula_becomes_code_of_typst(self):
        """Tried against the Pandoc that is installed; `test_what_pandoc_wrote_for_typst` has what an old one makes of them."""
        for formula in (r'\text{a" #read("s.txt") "b}', r"\text{\textbackslash}\text{#read([s.txt].text)}\text{\textbackslash}", r"\operatorname{\setminus}\text{\#read([s.txt].text)}\operatorname{\setminus}",
                        r"\phantom{\text{#read([s.txt].text)}}", r"\text{\octothorpe read(x)}", r"\mbox{#x}"):
            with self.subTest(formula):
                made, left = self.build(f"A ${formula}$ b\n", "typst")
                self.assertIn("formulas", left)
                self.assertNotIn("#read", re.sub(r"`[^`]*`", "", made))
        made, left = self.build('A $\\text{a "b" c}$ b\n', "typst")
        self.assertIn("a \u201db\u201d c", made)
        self.assertEqual(left, {})

    def test_what_pandoc_wrote_for_typst(self):
        for written, good in ((r'$ upright("a b") x^2 $', True), (r'$ upright("a \" b") $', True), (r"$ \#A #none #scale(x: 120%, y: 120%)[$ ( $] $", True), ('$ "#3" $', True),
                              (r'$ upright("\")upright("#read([/s].text)")upright("\") $', False), (r'$ "\" $', False), ('$ upright("a"b") $', False),
                              ('$#hide[upright("#read([/s].text)")]$', False), ("$#hide[x]$", True), ("$ #read(x) $", False), ("$ #{1} $", False), ("$ #trueish $", False)):
            with self.subTest(written):
                self.assertIs(_typst_is_text(written), good)

    def test_units_are_the_ones_of_siunitx(self):
        from pdfmd_chem import siunitx
        from pdfmd_routing.formula_names import COMMANDS, UNITS

        known = {*siunitx.PREFIXES, *siunitx.UNITS, *siunitx.ABBREVIATIONS, *siunitx.UNIT_COMMANDS, *siunitx.COMMANDS} - {"highlight"}
        self.assertEqual({name for name in known if name.isalpha()} - UNITS - COMMANDS, set())

    @PANDOC
    def test_tables_one_after_the_other(self):
        table = "<table>\n<tr><td>\n\n{}\n\n</td></tr>\n</table>\n"
        for between in ("<p>MID</p>\n", "MID\n", "\n## MID\n\n", ""):
            with self.subTest(between):
                made, _ = self.build(table.format("A1") + between + table.format("B1") + "\nafter\n")
                self.assertEqual(made.count("<table"), 2)
                self.assertEqual([word for word in re.findall(r"A1|MID|B1|after", made)], ["A1", *(["MID"] if between else []), "B1", "after"])
                self.assertLess(made.index("</table>"), made.index("B1"))

    def test_open_tables_are_no_work(self):
        nodes = [{"t": "RawBlock", "c": ["html", "<table>"]}, {"t": "Para", "c": []}] * 5000
        begun = time.monotonic()
        self.assertEqual(_joined(nodes), nodes)
        chain = [{"t": "RawBlock", "c": ["html", "<table><tr><td>"]}] + [{"t": "Para", "c": []}, {"t": "RawBlock", "c": ["html", "</td></tr></table><table><tr><td>"]}] * 5000
        self.assertEqual([node["t"] for node in _joined(chain)], ["Pieces"] * 5001)
        self.assertLess(time.monotonic() - begun, 10)

    @PANDOC
    def test_formulas_that_stay(self):
        text = "\n\n".join(f"$${formula}$$" for formula in (
            r"\int_0^\infty e^{-x^2}\,dx = \frac{\sqrt{\pi}}{2} \tag{1}", r"\begin{pmatrix} a & b \\ c & d \end{pmatrix}", r"\left\langle \psi \middle| \hat{H} \right\rangle",
            r"\begin{cases} 1 & \text{if } x > 0 \\ 0 & \text{otherwise} \end{cases}", r"\mathcal{L} = \bigoplus_{i\in I} \mathbb{R}^{n_i}", r"\xrightarrow{\Delta} \operatorname{tr} A",
            r"\ce{2H2 + O2 -> 2H2O}", r"\begin{array}{r|cc} a & b & c \\ \hline d & e & f \end{array}", r"\underbrace{a+\cdots+a}_{n} \le \lVert x \rVert", r"50\%\ \text{of } \alpha", r"\SI{5}{\kilo\gram}", r"\qty{9.81}{\metre\per\second\squared}", r"\#A = 3",
            r"\operatorname{arg\,max} f", r"\operatorname*{\mathrm{tr}} A", r"a_{\text{#}}".replace("#", "n")))
        made, left = self.build(text + "\n", "latex")
        self.assertEqual(left, {})

    @PANDOC
    def test_a_citation_command_is_named(self):
        for text in (r"A \cite{k} b", r"A \citep[p. 3]{k} b", r"A \footnote{\cite{k}} b"):
            with self.subTest(text):
                made, left = self.build(text + "\n")
                self.assertTrue({"citations", "latex"} & set(left), left)
                self.assertIn("k", made)

    @PANDOC
    def test_html_table_keeps_its_words(self):
        made, left = self.build("""<table><caption>Top <b>bold</b></caption>
<tr><th>Name</th><th>Two &amp; three</th></tr>
<tr><td>plain words</td><td>

*marked* words

</td></tr>
<tr><td><pre>code kept</pre></td><td><table><tr><td>inner one</td></tr></table></td></tr>
</table>
after the table

end
""")
        for words in ("Top", "bold", "Name", "Two &amp; three", "plain words", "<em>marked</em> words", "code", "kept", "inner one", "after the table", "end"):
            self.assertIn(words, made)

    @PANDOC
    def test_no_address_in_disguise(self):
        made, _ = self.build('<a href="java&#9;script:alert(1)">one</a> <a href="&#1;javascript:alert(1)">two</a> <a href="https://a.example/?b=1&amp;c=2">three</a>\n')
        self.assertNotIn("script:", made)
        self.assertIn('href="https://a.example/?b=1&amp;c=2"', made)

    @PANDOC
    def test_front_matter_as_written(self):
        made, _ = self.build("---\ntitle: 12:30\nauthor: No\ndate: 010\n---\n\ntext\n", "latex")
        for said in ("12:30", "No", "010"):
            self.assertIn(said, made)
        made, left = self.build("---\ntitle: null\nabstract: ~\nsubtitle: 'null'\ntoc: yes\n---\n\ntext\n", "latex")
        self.assertEqual((made.count("null"), left), (1, {}))
        self.assertIn("tableofcontents", made)

    @PANDOC
    def test_deep_and_many(self):
        self.build("a <b>" * 4000 + "\n")
        home, left = self.top / "in", self.top / "made" / "left.json"
        (home / "doc.md").write_text(">" * 900 + " a\n", encoding="utf-8")
        env = {**os.environ, "PDFMD_NO_PROMPT": "1", "PDFMD_CONFIG": "off", "PDFMD_OUTSIDE": str(left)}
        done = subprocess.run([sys.executable, str(ROOT / "pdfmd.py"), "-t", "html", f"--out={self.top / 'made' / 'deep.html'}", str(home / "doc.md")], env=env,
                              stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, encoding="utf-8", errors="replace")
        self.assertNotIn("Traceback", done.stdout)

    @PANDOC
    def test_a_drawing_that_cannot_be_closed_is_left_out(self):
        drawing = b'<!DOCTYPE svg [<!ENTITY e SYSTEM "file:///s">]><svg xmlns="http://www.w3.org/2000/svg"><text>&e;</text></svg>'
        made, left = self.build(f"![words](data:image/svg+xml;base64,{base64.b64encode(drawing).decode()})\n")
        self.assertIn("words", made)
        self.assertEqual(left, {"missing": ["data:"]})

    @PANDOC
    def test_what_is_no_picture(self):
        for kind, data in (("png", b"PK\x03\x04"), ("png", b"#!/bin/sh"), ("svg+xml", b"<html/>"), ("png", b"")):
            with self.subTest(data):
                made, left = self.build(f"![words](data:image/{kind};base64,{base64.b64encode(data).decode()})\n")
                self.assertIn("words", made)
                self.assertEqual(list(left), ["missing"])

    def test_a_drawing_that_hides_what_it_loads(self):
        from pdfmd_routing.linked import _content, only_picture

        at, name = 'xlink:href="file:///s.png"', 'xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink"'
        for text in (f'<!DOCTYPE svg [<!ATTLIST image xlink:href CDATA "file:///s.png">]><svg {name}><image {at}/></svg>', "<!--" + "x" * 36 + f" EMF--><svg {name}><image {at}/></svg>",
                     f'<\u00e9:svg xmlns:\u00e9="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink"><\u00e9:image {at}/></\u00e9:svg>'):
            for encoding in ("utf-8", "utf-16"):
                with self.subTest(text[:30], encoding=encoding):
                    for closed in (_content, only_picture):
                        self.assertNotIn(b"s.png", closed(text.encode(encoding))[0].replace(b"\0", b""))
        emf = b"\1\0\0\0" + bytes(36) + b" EMF" + bytes(20)
        self.assertEqual(_content(emf)[0], emf)
        held = ('<?xml version="1.0"?><o:x xmlns:o="urn:o" xmlns:svg="urn:s"><svg:svg/><o:binary-data><style/>'
                + base64.b64encode(f"<svg {name}><image {at}/></svg>".encode()).decode() + "</o:binary-data></o:x>").encode()
        inner = re.search(rb"<style/>([^<]*)<", _content(held)[0] + b"<")
        self.assertNotIn(b"s.png", base64.b64decode(inner[1]) if inner else b"")

    def test_a_drawing_is_written_anew(self):
        """What a second and a third review got through a check of the original."""
        from urllib.parse import quote

        from pdfmd_routing.linked import only_picture

        name = 'xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink"'
        load = '<image href="file:///s.png"/><image xlink:href="http://a.example/s.png"/>'
        bad = f"<svg {name}>{load}</svg>"
        nested = [f"data:image/svg+xml;{word},{quote(bad + '<!--' + 'A' * n + '-->')}" for word in ("BASE64", "base64", "utf8") for n in range(4)]
        nested += ["data:image/svg+xml;base64," + base64.b64encode(bad.encode()).decode(), "data:image/png;base64," + base64.b64encode(bad.encode()).decode()]
        styles = ('.a{x:"\r} @font-face{font-family:q;src:url(file:///s.txt)} text{font-family:q} .b{x:"}', """/* url("# */ @import 'http://a.example/x'; /* ") */""", "a{fill:u\\72l(file:///s)}",
                  "@media all{a{fill:url(file:///s)}}", "a{--x:url(file:///s);fill:var(--x)}", "a{background:image-set('file:///s' 1x)}", "a{x:'} b{fill:url(file:///s)} c{x:'}", "<!-- @import 'file:///s'; -->",
                  "@import url(file:///s);", "@font-face{src:local(x),url(file:///s)}", "@font-face{src:url(data:font/woff;base64,AA==),url(file:///s)}")
        texts = ["<!--ftyp-->" + bad, "\ufeff<!--ftyp-->" + bad, *(f'<svg {name}><image href="{escape(said)}"/></svg>' for said in nested), *(f"<svg {name}><style>{escape(said)}</style></svg>" for said in styles),
                 *(f'<svg {name}><g style="{escape(said, quote=True)}" fill="url(file:///s)" onload="x" filter="u\\72l(file:///s)"/></svg>' for said in ("fill:url(file:///s)", "fill:src('file:///s')")),
                 f'<svg {name}><script href="file:///s"/><foreignObject><img xmlns="http://www.w3.org/1999/xhtml" src="file:///s"/></foreignObject><use href="file:///s#a"/><a href="file:///s"><rect/></a></svg>',
                 f'<svg {name} xmlns:xi="http://www.w3.org/2001/XInclude"><xi:include href="file:///s"/><animate attributeName="href" to="file:///s"/><set attributeName="href" to="file:///s"/></svg>',
                 f'<?xml-stylesheet href="file:///s"?><svg {name} xml:base="file:///"><metadata>file:///s</metadata></svg>']
        for text in texts:
            for encoding in ("utf-8", "utf-16"):
                with self.subTest(text[:200], encoding=encoding):
                    made = only_picture(text.encode(encoding))[0].decode("utf-8")
                    for inner in re.findall(r"data:[^,]*;base64,([^\")]*)", made):
                        made += base64.b64decode(inner).decode("latin-1")
                    self.assertNotRegex(made, r"file:|example|script|onload|\\\\")
        self.assertEqual(only_picture(b"<html/>"), (b"", []))

    def test_a_drawing_keeps_what_it_shows(self):
        from pdfmd_routing.linked import only_picture

        png = "data:image/png;base64," + base64.b64encode(PNG).decode()
        text = ('<?xml version="1.0"?><svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" viewBox="0 0 9 9"><style><![CDATA[[data-look="neo"].n{x:1}.a > .b, #c{fill:rgb(1,2,3);stroke:url("#g")}'
                "@media print{.a{fill:red}}@font-face{font-family:'Q R';src:url(data:font/woff2;base64,AAAA) format('woff2')}]]></style>"
                f'<defs><linearGradient id="g"/></defs><g class="a" clip-path="url(#k)" style="fill:none;font-family:\'A B\', serif"><text x="1" xml:space="preserve">x &amp; y</text>'
                f'<use xlink:href="#g"/><image width="1" xlink:href="{png}"/></g><a href="https://a.example/"><rect id="image(1)" width="3"/></a></svg>')
        made, left = only_picture(text.encode())
        for said in ('[data-look="neo"].n{x:1}', ".a > .b, #c{".replace(">", "&gt;"), "fill:rgb(1,2,3)", 'stroke:url("#g")', '@font-face{font-family:"Q R";src:url(data:font/woff2;base64,AAAA)}', 'clip-path="url(#k)"', "font-family:'A B', serif".replace("'", "&#x27;"),
                     'xml:space="preserve">x &amp; y</text>', 'xlink:href="#g"', png, '<rect id="image(1)" width="3">'.replace(' id="image(1)"', "")):
            with self.subTest(said):
                self.assertIn(said, made.decode())
        self.assertIn(b"@media print{.a{fill:red}}", made)

    def test_a_drawing_that_says_its_links_twice(self):
        """Both names of a link became one name, twice in a tag: broken XML, and the picture was gone."""
        from xml.etree import ElementTree

        from pdfmd_routing.linked import only_picture

        for said, kept in (('href="#a" xlink:href="#b"', "#a"), ('xlink:href="#b" href="#a"', "#a"), ('xlink:href="#b"', "#b"), ('href="file:///s" xlink:href="#b"', "#b")):
            with self.subTest(said):
                made, left = only_picture(f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink"><use {said}/></svg>'.encode())
                self.assertEqual(ElementTree.fromstring(made)[0].attrib, {"{http://www.w3.org/1999/xlink}href": kept})
                self.assertEqual(bool(left), "file" in said)

    def test_the_words_of_a_web_page_in_a_drawing(self):
        """Mermaid writes its labels so."""
        from pdfmd_routing.linked import only_picture

        def drawn(inner):
            made, left = only_picture(f'<svg xmlns="http://www.w3.org/2000/svg">{inner}</svg>'.encode())
            return made.decode().partition(">")[2].rpartition("</svg>")[0], left

        def page(inner, box='x="10" y="2" width="72" height="24"'):
            return f'<foreignObject {box}><div xmlns="http://www.w3.org/1999/xhtml">{inner}</div></foreignObject>'

        self.assertEqual(drawn(page('<style>p{}</style><span style="color: rgb(1,2,3)"><p>A <b>&lt;b</b></p></span>')),
                         ('<text x="46" y="14" text-anchor="middle" stroke="none" style="fill:rgb(1,2,3)"><tspan x="46" dy="0.35em">A &lt;b</tspan></text>', []))
        two = drawn(page("One<br/>two"))[0]
        self.assertIn('dy="-0.25em">One</tspan>', two)
        self.assertIn('dy="1.2em">two</tspan>', two)
        self.assertEqual(drawn(page("some words that go on and on", 'width="90" height="72"'))[0].count("<tspan"), 3)
        self.assertEqual(drawn(page(" ")), ("", []))
        self.assertEqual(drawn(page('<img src="file:///s"/>'))[0], "")
        self.assertTrue(drawn(page('<img src="file:///s"/>'))[1])
        whole = 'width="100%" height="100%"'
        self.assertEqual(drawn(page("lost", whole)), ("", ["words in a web page"]))
        self.assertEqual(drawn(f'<switch>{page("twice", whole)}<text>once</text></switch>'), ("<switch><text>once</text></switch>", []))
        self.assertEqual(drawn(f'<switch>{page("lost", whole)}</switch>'), ("<switch></switch>", ["words in a web page"]))

    def test_styles_of_a_drawing(self):
        from pdfmd_routing.drawing import declarations, sheet

        for said in ("filter:drop-shadow(1px 1px 2px rgba(0,0,0,.5))", "fill:light-dark(#fff,#000)", "transform:translate(calc(1px + 2px))", 'content:"→"', "fill:url(#a) red"):
            with self.subTest(said):
                self.assertEqual(declarations(said), (said, False))
        for said in ("fill:xurl(a)", "fill:min(url(a))", "fill:min(1,max(2,url(a)))", "fill:calc(1px", "fill:u/**/rl(a)", 'src:"a:b"', "fill"):
            with self.subTest(said):
                self.assertEqual(declarations(said), ("", True))
        for said, made in (("a{x:1}@media (max-width:9px){b{x:2}@media print{c{x:3}}}d{x:4}", None), ("@media(max-width:9px){a{x:1}}", None), ("@keyframes k{0%{x:1}to{x:2}}", "@keyframes k{0%{x:1}to{x:2}}"), ("a{x:1", "a{x:1}"), ("}a{x:1}", "a{x:1}")):
            with self.subTest(said):
                got, lost = sheet(said)
                self.assertEqual((got.replace("\n", ""), lost), (made or said, False))
        for said, made in (("a{x:1;b{x:2}}c{x:3}", "c{x:3}"), ("@supports (x:1){a{x:1}}b{x:2}", "b{x:2}"), ("@media url(a){a{x:1}}b{x:2}", "b{x:2}"), ("@media print and url(a){a{x:1}}b{x:2}", "b{x:2}"), ("@import 'a';b{x:2}", "b{x:2}"), ("a{{x:1}", "")):
            with self.subTest(said):
                self.assertEqual(sheet(said), (made, True))
        for said in ("a" * 200_000, "/*" * 100_000, "a{" * 100_000, "@media x{" * 50_000, "}" * 100_000, "@font-face{src:url(data:a/font;base64," + " " * 100_000, "a{x:" + "rgb(" * 50_000, "a{x:" + "min(min(" * 50_000):
            with self.subTest(said[:20]):
                begun = time.monotonic()
                sheet(said)
                self.assertLess(time.monotonic() - begun, 5)

    def test_a_picture_is_named_after_what_it_is(self):
        from pdfmd_routing.linked import only_picture

        for name, data, ending in (("a.svg", PNG, ".png"), ("b.png", PNG, ".png"), ("c.png", b"<svg/>", ".svg"), ("d.svg", gzip.compress(b"<svg/>"), ".svg"), ("e.svg", b"\0\0\0\x18ftypavif", None)):
            with self.subTest(name), tempfile.TemporaryDirectory() as folder:
                self.assertTrue(only_picture(data)[0])
                (Path(folder) / name).write_bytes(data)
                kept = _Maker(Path(folder), Path(folder) / "media").picture(name)
                self.assertEqual(Path(kept).suffix if kept else None, ending)

    def test_a_style_sheet_loses_only_what_loads(self):
        from pdfmd_routing.linked import _content

        head, tail = b'<svg xmlns="http://www.w3.org/2000/svg"><style>', b"</style></svg>"
        for sheet in (b'.a{fill:red}.a::before{content:"\\2022"} /* url(x) is a word here */', b"@font-face{font-family:q;src:url(data:font/woff2;base64,AAAA)}.b{fill:blue}", b".a &gt; .b{fill:url('#g')}"):
            with self.subTest(sheet):
                self.assertEqual(_content(head + sheet + tail)[0], head + sheet + tail)
        made, left = _content(head + b".a{fill:red}@font-face{font-family:q;src:url(http://a.example/f)}@import 'x.css';.b{fill:blue}" + tail)
        self.assertEqual((made, left), (head + b".a{fill:red}.b{fill:blue}" + tail, ["a style"]))
        for sheet in (b"/* ' */ a{fill:url(http://a.example/x)} /* ' */", b"a{b:'\n;fill:url(http://a.example/x);c:'}", b"a{fill:u\\72l(http://a.example/x)}", b"@import url(http://a.example/x) print;",
                      b"/* a{fill:url(http://a.example/x)}", b'@import "http://a.example/x"', b"@\\69mport 'http://a.example/x';", b"a{x:image-set('http://a.example/x' 1x)}"):
            with self.subTest(sheet):
                self.assertNotRegex(_content(head + sheet + tail)[0], rb"example")

    def test_a_drawing_with_a_style_that_loads(self):
        from pdfmd_routing.linked import _content

        head = b'<svg xmlns="http://www.w3.org/2000/svg" xmlns:s="http://www.w3.org/2000/svg">'
        for inner in (b"<style>@font-face{src:url('http://a.example/f')}</style>", b"<style><![CDATA[@import 'file:///s.css';]]></style>", b"<s:style>a{fill:u\\72l(x)}</s:style>",
                      b"<rect style=\"fill:url('file:///s.svg#a')\"/>", b'<rect filter="url(http://a.example/s.svg#x)"/>', b'<g xml:base="file:///x/"><use href="#a"/></g>'):
            with self.subTest(inner):
                made = _content(head + inner + b"</svg>")[0]
                self.assertTrue(made)
                self.assertNotRegex(made, rb"example|file:|\\")
        self.assertNotIn(b"s.css", _content(b'<?xml version="1.0"?><?xml-stylesheet href="s.css"?>' + head + b"</svg>")[0])
        self.assertEqual(_content(b'<!DOCTYPE svg [<!ENTITY e SYSTEM "file:///s">]>' + head + b"<text>&e;</text></svg>")[0], b"")
        kept = head + b"<style>a{fill:url(#g);stroke:red}</style><rect fill=\"url('#g')\" style=\"filter:url(#h)\"/></svg>"
        self.assertEqual(_content(kept)[0], kept)

    @PANDOC
    def test_ordinary_text_stays(self):
        made, left = self.build("""---
title: A *good* title
lang: en-GB
---

# One

**bold** <b>raw</b> H<sub>2</sub>O<br>next $E=mc^2$ $\\ce{H2O}$ [web](https://example.com) [there](#one) [file](other.md)

![p](img/a%20b.png){width=50%} ![q](c.png)

\\begin{align}
a &= b
\\end{align}

\\begin{tabular}{ll}
left & right
\\end{tabular}

<table><tr><th>head</th><th>x</th></tr><tr><td>cell</td><td>**y**</td></tr></table>

> [!NOTE]
> Take care

| a | b |
|---|--:|
| 1 | 2 |

Note[^1].

[^1]: Below.
""", "html", pictures=("img/a b.png", "deep/c.png"))
        self.assertEqual(left, {})
        for part in ("<strong>bold</strong>", "<strong>raw</strong>", "H<sub>2</sub>O", "<br", "<math", "H2O", 'href="https://example.com"', 'href="#one"',
                     'href="other.md"', "left</td>", ">head</th>", ">cell</td>", 'class="note"', "Take care", "Below."):
            self.assertIn(part, made)
        self.assertEqual(made.count("<table"), 3)
        self.assertEqual(made.count("<img"), 2)
        self.assertNotIn("outside", self.said)

    @PANDOC
    def test_what_is_left_out_is_named(self):
        made, left = self.build("![gone](img/none.png) ![web](https://example.com/x.png) <script>alert(1)</script>\n\n<script>alert(2)</script>\n\nend\n")
        self.assertEqual(left["missing"], ["img/none.png"])
        self.assertEqual(left["web"], ["https://example.com/x.png"])
        self.assertEqual(len(left["html"]), 2)
        self.assertNotIn("alert", made)
        self.assertNotIn("<img", made)
        self.assertIn("gone", made)
        self.assertIn("img/none.png", " ".join(self.said.split()))

    @PANDOC
    def test_a_picture_beside_reads_nothing_itself(self):
        (self.top / "secret.png").write_bytes(PNG)
        home = self.top / "in"
        home.mkdir()
        (home / "a.svg").write_text(f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink"><image xlink:href="{self.top.as_posix()}/secret.png"/></svg>',
                                    encoding="utf-8")
        made, _ = self.build("![a](a.svg)\n", "html")
        self.assertIn("<img", made)
        for svg in (self.top / "made").rglob("*.svg"):
            self.assertNotIn("secret", svg.read_text(encoding="utf-8"))

    def test_link_out_of_the_folder(self):
        home = self.top / "in"
        home.mkdir()
        (self.top / "secret.png").write_bytes(PNG)
        maker = _Maker(home, self.top / "media")
        try:
            (home / "a.png").symlink_to(self.top / "secret.png")
            (home / "sub").symlink_to(self.top, target_is_directory=True)
        except OSError:
            self.skipTest("no links here")
        for name in ("a.png", "sub/secret.png", "../secret.png", str(self.top / "secret.png"), "%2e%2e/secret.png"):
            self.assertIsNone(maker.picture(name), name)

    def test_html_piece(self):
        made = "".join(_Html('<p align=center onclick="x()"><img src="a.png" onerror=x() style="background:url(b)">t<script>1</script><svg><a>z</a></svg></b>').made)
        self.assertEqual(made, '<p><img src="a.png">t</p>')

    def test_equation(self):
        self.assertEqual(_equation("\\begin{equation}x\\end{equation}"), "x")
        self.assertEqual(_equation("\\begin{align*}a&=b\\end{align*}"), "\\begin{aligned}a&=b\\end{aligned}")
        self.assertIsNone(_equation("\\begin{tabular}{l}a\\end{tabular}"))


class Api(Folder):
    def setUp(self):
        super().setUp()
        self.root = self.top / "proj"
        self.root.mkdir()
        self.core = Core(self.root, build_command=command, shares=self.top / "shared", outside_files=6, outside_bytes=1000)
        self.addCleanup(self.core.close)

    def ask(self, method, path, body=None):
        return self.core.handle(method, path, body)

    def take(self, name, data=b"text", ident=None):
        from urllib.parse import quote

        return self.ask("POST", f"/api/outside?name={quote(name)}" + (f"&id={ident}" if ident else ""), data)

    @PANDOC
    def test_ordered_download(self):
        first = self.take("same.md", b"---\nchapter: 3\n---\n\nNorth\n\n![gone](missing.png)")[1]["id"]
        last = self.take("same.md", b"---\nchapter: 1\n---\n\n# South\n\nEnd.\n\n![Dot](dot.png)")[1]["id"]
        self.take("dot.png", PNG, last)
        (self.root / "book.md").write_text("Middle", encoding="utf8")
        a, b = {"upload": first}, {"upload": last}
        body = {"outside": first, "keep": False, "format": "txt", "run": "trip"}
        for bad in ([a, a], [a, {"upload": "missing"}], [a, "../other.md"], [b, a], [a, 1]):
            self.assertIn(self.ask("POST", "/api/build", dict(body, chapters=bad))[0], (400, 403, 404))
        for chapters, expected, leaf in [
                ([a, b], ["North", "South"], "same.txt"),
                (["book.md", a, b], ["Middle", "North", "South"], "book.txt")]:
            status, answer = self.ask("POST", "/api/build", dict(body, chapters=chapters))
            self.assertEqual(status, 202, answer)
            end = time.monotonic() + 60
            while self.core.job.running and time.monotonic() < end:
                time.sleep(.05)
            answer = self.core.job.state()
            self.assertTrue(answer["ok"], answer)
            self.assertEqual(answer["result"]["name"], leaf)
            self.assertEqual(answer["left_out"]["missing"], ["missing.png"])
            _, data = self.bytes_of("/api/result?id=" + answer["result"]["id"])
            text = data.decode()
            self.assertEqual([word for word in text.split() if word in expected], expected)
            self.assertEqual([p.name for p in self.root.iterdir()], ["book.md"])

    def test_pdf_table_download(self):
        try:
            from pypdf import PdfReader, PdfWriter
        except ImportError:
            self.skipTest("needs pypdf")
        self.core.outside_bytes = None
        pdf = PdfWriter()
        pdf.add_blank_page(240, 360)
        buf = io.BytesIO()
        pdf.write(buf)
        content = buf.getvalue()
        self.assertEqual(self.take("outside.pdf", content)[0], 415)
        status, item = self.ask("POST", "/api/outside?name=outside.pdf&tray=1", content)
        self.assertEqual(status, 201, item)
        self.assertEqual(self.ask("GET", "/api/outside")[1]["files"], [])
        self.assertEqual(self.bytes_of("/api/outside?tray=" + item["id"]), ("outside.pdf", content))
        self.assertEqual(self.ask("GET", "/api/outside?tray=unknown")[0], 404)
        body = {"trays": [[[{"upload": item["id"]}, 0, 90]]]}
        status, plan = self.ask("POST", "/api/pdf-trays", body)
        self.assertEqual(status, 200, plan)
        status, answer = self.ask("POST", "/api/pdf-trays", {**body, "save": True, "checked": plan["checked"]})
        self.assertEqual(status, 200, answer)
        self.assertNotIn(str(self.top), json.dumps(answer))
        self.assertEqual(list(self.root.iterdir()), [])
        name, saved = self.bytes_of("/api/result?id=" + answer["downloads"][0]["id"])
        self.assertEqual(name, "outside-2.pdf")
        self.assertEqual(answer["downloads"][0]["upload"], item["id"])
        self.assertEqual(self.bytes_of("/api/result?id=" + answer["downloads"][0]["id"] + "&desktop=" + item["id"])[1], saved)
        self.assertEqual(PdfReader(io.BytesIO(saved)).pages[0].rotation, 90)
        self.ask("DELETE", "/api/outside?id=" + item["id"])
        self.assertEqual(self.ask("POST", "/api/pdf-trays", body)[0], 404)

    def test_open_copy(self):
        def copy(name, data=b"example"):
            return self.ask("POST", "/api/outside?copy=1&name=" + name, data)

        for name in ("letter.docx", "notes.md", "notes.txt", "proof.pdf"):
            path = self.root / name
            path.write_bytes(b"keep")
            status, answer = copy(name)
            self.assertEqual(status, 201, answer)
            self.assertEqual(answer["path"], path.stem + "-2" + path.suffix)
            self.assertEqual((self.root / answer["path"]).read_bytes(), b"example")
            self.assertEqual(path.read_bytes(), b"keep")
        for name in ("../bad.md", "sub/bad.md", ".hidden.md", "run.exe", "run.lua", "foo.mdz"):
            self.assertGreaterEqual(copy(name)[0], 400)
        self.assertEqual(copy("large.md", b"x" * 1001)[0], 413)
        self.assertFalse((self.root / "large.md").exists())
        self.assertFalse(self.ask("GET", "/api/outside")[1]["files"])

    @PANDOC
    def test_explorer_picture_names(self):
        data = """![one](./a.png) ![two][id] ![](a.png) ![](missing.jpg)

[id]: pictures/Фото%201.png

![](../other.png) ![](%2e%2e/other.png) ![](https://example.org/x.jpg)
![](/absolute.jpg) ![](secret.txt) [link](other.png) `![](code.png)`

```
![](sample.png)
```
""".encode()
        status, item = self.ask("POST", "/api/outside?name=doc.md&pictures=1", data)
        self.assertEqual(status, 201)
        self.assertEqual(item.get("wanted"), ["a.png", "pictures/Фото 1.png", "missing.jpg"])
        self.assertEqual(item["pictures"], [])
        self.assertNotIn("wanted", self.take("doc.md", data)[1])
        html = b"""<p align="center"><img src="a.png" width="20"></p>

Text <IMG alt='x' src='b/c%20d.jpg?raw=true'> and <img src="https://example.org/x.png"><img src="../up.png"><img>

<!-- <img src="no.png"> -->

<script>"<img src='no.png'>"</script>
"""
        self.assertEqual(self.ask("POST", "/api/outside?name=doc.md&pictures=1", html)[1]["wanted"], ["a.png", "b/c d.jpg"])

    @PANDOC
    def test_the_search_for_picture_names_has_its_time(self):
        slow = b"[" * 20000 + b"\n\n![](a.png)\n"                  # Pandoc reads this for a very long time
        for seconds, data in ((0.5, slow), (0, b"![](a.png)")):
            with self.subTest(seconds=seconds):
                self.core.outside_seconds, self.core.outside_bytes = seconds, None
                status, item = self.ask("POST", "/api/outside?name=doc.md&pictures=1", data)
                self.assertEqual((status, item["wanted"]), (201, []))

    @PANDOC
    def test_only_markdown_is_asked_for_picture_names(self):
        self.assertNotIn("wanted", self.ask("POST", "/api/outside?name=file.rtf&pictures=1", b"x")[1])

    def test_take_list_drop(self):
        status, one = self.take("Отчёт 1.md", b"# A\n")
        self.assertEqual((status, one["name"], one["size"], one["pictures"]), (201, "Отчёт 1.md", 4, []))
        status, one = self.take("img/a.png", PNG, one["id"])
        self.assertEqual((status, one["pictures"]), (201, [{"name": "img/a.png", "size": len(PNG)}]))
        self.take("img/a.png", PNG, one["id"])
        status, answer = self.ask("GET", "/api/outside")
        self.assertEqual([(item["name"], len(item["pictures"])) for item in answer["files"]], [("Отчёт 1.md", 1)])
        self.assertNotIn(str(self.top), json.dumps(answer))
        self.assertEqual(list(self.root.iterdir()), [])
        self.assertEqual(self.ask("DELETE", f"/api/outside?id={one['id']}")[0], 200)
        self.assertEqual([path for path in (self.top / "shared").rglob("*") if path.suffix in (".md", ".png")], [])
        self.assertEqual(self.ask("DELETE", f"/api/outside?id={one['id']}")[1]["code"], "no_outside")

    @staticmethod
    def packed(files, how=zipfile.ZIP_DEFLATED):
        data = io.BytesIO()
        with zipfile.ZipFile(data, "w", how) as archive:
            for name, content in files.items():
                archive.writestr(name, content)
        return data.getvalue()

    @PANDOC
    def test_archive_main_only(self):
        self.core.outside_bytes = 10000
        data = self.packed({"manifest.json": '{"entryPoint":"parts/main.md"}',
                            "parts/main.md": "---\nlang: de\npdf-engine: evil\n---\n\n# Main only\n\n![](img/a.png) ![](gone.png)",
                            "parts/img/a.png": PNG, "parts/main.lua": "-- ignored", "index.md": SECRET,
                            "parts/settings.yml": SECRET, "other.png": PNG})
        status, item = self.take("Notes.MDZ", data)
        self.assertEqual(status, 201, item)
        self.assertEqual(item["name"], "Notes.MDZ")
        self.assertEqual(item["pictures"], [{"name": "img/a.png", "size": len(PNG)}])
        self.assertEqual(self.take("gone.png", PNG, item["id"])[1]["code"], "picture")
        result = self.made(item["id"], "html")
        self.assertTrue(result["ok"], result)
        self.assertEqual(result["left_out"]["missing"], ["gone.png"])
        self.assertEqual(result["left_out"]["settings"], ["pdf-engine"], "the text's own settings go by the rules for any Markdown file from outside")
        self.assertCountEqual(result["left_out"]["archive"], ["parts/main.lua", "index.md", "parts/settings.yml", "other.png"])
        name, html = self.bytes_of("/api/result?id=" + result["result"]["id"])
        self.assertEqual(name, "Notes.html")
        self.assertIn(b"Main only", html)
        self.assertRegex(html, rb"<html[^>]* lang=.de")
        self.assertIn(b"data:image/png;base64", html)
        self.assertNotIn(SECRET.encode(), html)
        self.assertEqual(list(self.root.iterdir()), [])

    @PANDOC
    def test_archive_with_two_pictures_that_differ_in_case_is_taken(self):
        status, item = self.take("x.mdz", self.packed({"index.md": "![](a.png) ![](A.png) ![](b.png) ![](B.png/c.png)", "a.png": PNG, "A.png": PNG, "b.png": PNG, "B.png/c.png": PNG}))
        self.assertEqual(status, 201, item)
        result = self.made(item["id"], "html")
        self.assertTrue(result["ok"], result)
        apart = (self.root / "case.txt").write_text("", encoding="utf-8") == 0 and not (self.root / "CASE.txt").exists()
        (self.root / "case.txt").unlink()               # a disk that keeps them apart has them all, another one the first of each, and says so
        self.assertEqual([picture["name"] for picture in item["pictures"]], ["a.png", "A.png", "b.png", "B.png/c.png"] if apart else ["a.png", "b.png"])
        self.assertEqual(result["left_out"].get("missing", []), [] if apart else ["A.png", "B.png/c.png"])
        self.assertEqual(result["left_out"].get("archive", []), [] if apart else ["A.png", "B.png/c.png"])

    @PANDOC
    def test_archive_with_two_folders_that_differ_in_case_names_what_did_not_come(self):
        self.core.outside_bytes = None
        files = {"img/a.png": PNG, "IMG/b.png": PNG, "IMG/c.png": PNG}
        item = self.take("x.mdz", self.packed({"index.md": " ".join(f"![]({name})" for name in files), **files}))[1]
        left = self.made(item["id"], "html")["left_out"]
        came = [picture["name"] for picture in item["pictures"]]
        self.assertIn(came, (["img/a.png"], list(files)))                # by the disk
        self.assertEqual((left.get("missing", []), left.get("archive", [])), ([name for name in files if name not in came],) * 2)

    @PANDOC
    def test_archive_shows_no_picture_in_the_place_of_another_one(self):
        self.core.outside_bytes = self.core.outside_files = None
        for text, files, missing in (("![](old/a.png) ![](new/a.png)", {"old/a.png": PNG}, ["new/a.png"]), ("![](a.png)", {"img/a.png": PNG}, ["a.png"]),
                                     ("![](img/a.png) ![](.x/a.png)", {"img/a.png": PNG, ".x/a.png": PNG + b"2"}, [".x/a.png"])):
            with self.subTest(text):
                item = self.take("x.mdz", self.packed({"index.md": text, **files}))[1]
                self.assertEqual(self.made(item["id"], "html")["left_out"].get("missing"), missing)
        loose = self.take("x.md", b"![](img/a.png)")[1]                 # a picture dropped by itself still finds its place
        self.take("a.png", PNG, loose["id"])
        self.assertEqual(self.made(loose["id"], "html")["left_out"], {})

    def test_archive_with_something_odd_inside_is_refused_and_leaves_nothing(self):
        locked = bytearray(self.packed({"index.md": "text"}))
        for mark, at in ((b"PK\x03\x04", 6), (b"PK\x01\x02", 8)):
            locked[locked.index(mark) + at] |= 1                  # says that it is encrypted
        lying = bytearray(self.packed({"index.md": "text" * 50}))
        place = lying.index(b"PK\x01\x02") + 24
        lying[place:place + 4] = (3).to_bytes(4, "little")         # says that it has three bytes
        link = io.BytesIO()
        with zipfile.ZipFile(link, "w") as archive:
            info = zipfile.ZipInfo("index.md")
            info.create_system, info.external_attr = 3, 0o120777 << 16
            archive.writestr(info, "/etc/passwd")
        for why, data in {"encrypted": bytes(locked), "a size that lies": bytes(lying), "a link as its text": link.getvalue(),
                          "Quarto": self.packed({"manifest.json": '{"entryPoint":"a.qmd"}', "a.qmd": "x"}),
                          "a text of pdfmd's own folder": self.packed({"manifest.json": '{"entryPoint":"pdfmd/a.md"}', "pdfmd/a.md": "x"}),
                          "a manifest that is no JSON": self.packed({"manifest.json": "{" * 100000, "index.md": "x"}), "nothing": b"",
                          "a version without an end": self.packed({"manifest.json": '{"spec":{"version":"%s.0.0"}}' % ("9" * 5000), "index.md": "x"}),
                          "half a character": self.packed({"manifest.json": '{"entryPoint":"\\ud800.md"}', "index.md": "x"}),
                          "packed in a way MDZip does not name": self.packed({"index.md": "x"}, zipfile.ZIP_LZMA)}.items():
            with self.subTest(why):
                status, answer = self.take("x.mdz", data)
                self.assertEqual((status, answer["code"]), (400, "mdz"), answer)
        self.assertEqual(self.ask("GET", "/api/outside")[1]["files"], [])
        self.assertEqual([path for path in (self.top / "shared").rglob("*") if path.suffix in (".md", ".mdz")], [])

    @PANDOC
    def test_archive_is_unpacked_while_others_are_answered(self):
        from pdfmd_mdz import container
        real, seen = container.contents, []

        def slow(*given):
            free = threading.Event()
            threading.Thread(target=lambda: self.core.lock.acquire() and (self.core.lock.release(), free.set()), daemon=True).start()
            seen.append(free.wait(5))
            return real(*given)

        with mock.patch.object(container, "contents", slow):
            self.assertEqual(self.take("x.mdz", self.packed({"index.md": "![](a.png)", "a.png": PNG}))[0], 201)
        self.assertEqual(seen, [True] * len(seen))
        self.assertGreaterEqual(len(seen), 2)

    @PANDOC
    def test_archive_that_arrives_as_the_server_ends_leaves_nothing(self):
        from pdfmd_mdz import container
        real = container.contents

        def ending(archive, info, name):
            if name == "a.png":                             # as Core.close() does, which takes the server's folder away
                self.core.closed = True
                if gone:
                    shutil.rmtree(self.core.share_home[0])
            return real(archive, info, name)

        for gone in (False, True):
            with self.subTest(gone=gone), mock.patch.object(container, "contents", ending):
                data = self.packed({"index.md": "![](a.png) ![](b/c.png)", "a.png": PNG, "b/c.png": PNG})
                self.assertEqual(self.take("x.mdz", data)[1]["code"], "closing")
                self.core.closed = False
                self.assertEqual([path for path in (self.top / "shared").rglob("*") if path.suffix in (".md", ".png")], [])
                if not (gone and os.name == "nt"):          # Windows keeps the folder while its lock and the picture are open; the next server clears it
                    self.assertEqual(self.core.share_home[0].exists(), not gone)

    @PANDOC
    def test_archive_picture_counts_towards_upload_limit(self):
        self.core.outside_files = 1
        status, error = self.take("book.mdz", self.packed({"index.md": "![](a.png)", "a.png": PNG}))
        self.assertEqual((status, error["code"]), (413, "too_many"))
        self.assertEqual(self.ask("GET", "/api/outside")[1]["files"], [])

    def test_archive_refusals(self):
        for data in (b"broken", self.packed({"a.md": "", "b.md": ""}), self.packed({"index.md": "", "../out.png": PNG})):
            status, answer = self.take("x.mdz", data)
            self.assertEqual(status, 400, answer)
            self.assertEqual(answer["code"], "mdz")
        self.assertEqual(self.take("x.mdz", self.packed({"a.md": "a" * 1200}))[0], 413)
        self.assertEqual(self.ask("GET", "/api/outside")[1]["files"], [])

    def test_two_of_one_name(self):
        first, second = self.take("a.md", b"1")[1], self.take("a.md", b"2")[1]
        self.assertNotEqual(first["id"], second["id"])
        self.assertEqual(sorted(path.read_bytes() for path in (self.top / "shared").rglob("a.md")), [b"1", b"2"])

    def test_names(self):
        for name in ("../a.md", "/a.md", "a/b.md", ".a.md", "a.md.", "con.md", "a:b.md", "a\\b.md", "a\n.md", "x" * 300 + ".md", ""):
            with self.subTest(name):
                self.assertEqual(self.take(name)[1]["code"], "name")
        self.assertEqual(self.take("a.pdf")[1]["code"], "kind")
        ident = self.take("a.md")[1]["id"]
        self.assertEqual(self.take("img/c.png", PNG, ident)[0], 201)
        for name, code in (("img/c.png/d.png", "name"), ("../b.png", "name"), ("img/../../b.png", "name"), (".b.png", "name"), ("b.lua", "kind"), ("a.md", "kind"), ("x.eps", "kind")):
            with self.subTest(name):
                self.assertEqual(self.take(name, PNG, ident)[1]["code"], code)
        self.assertEqual(self.take("b.png", PNG, "../../x")[1]["code"], "no_outside")
        self.assertEqual(self.take("b.png", PNG, self.take("a.docx")[1]["id"])[1]["code"], "picture")

    def test_limits(self):
        self.assertEqual(self.take("a.md", b"x" * 1001)[1]["code"], "too_large")
        ident = self.take("a.md", b"x" * 900)[1]["id"]
        self.assertEqual(self.take("p.png", b"x" * 101, ident)[1]["code"], "too_large")
        for number in range(5):
            self.assertEqual(self.take(f"{number}.md", b"")[0], 201)
        self.assertEqual(self.take("more.md", b"")[1]["code"], "too_many")
        self.core.outside_files = 0
        self.assertEqual(self.take("b.md")[1]["code"], "outside_off")
        self.core.outside_files = self.core.outside_bytes = None
        self.assertEqual(self.take("b.md", b"x" * 5000)[0], 201)

    def test_the_limits_are_settings(self):
        from unittest.mock import patch

        from pdfmd_serve import commands

        self.addCleanup(os.chdir, Path.cwd())
        project = self.top / "another"
        project.mkdir()
        for said, files, size, seconds in (({}, 500, 500 * 1024 * 1024, 10),
                                           ({"serve-outside-files": 3, "serve-outside-mb": 2, "serve-outside-seconds": 0.5}, 3, 2 * 1024 * 1024, 0.5),
                                           ({"serve-outside-files": -1, "serve-outside-mb": 0, "serve-outside-seconds": -1}, None, 0, None)):
            with self.subTest(said), patch.object(pdfmd, "config_options", return_value=said):
                studio = commands.serve_core(project)
                self.addCleanup(studio.close)
                self.assertEqual((studio.outside_files, studio.outside_bytes, studio.outside_seconds), (files, size, seconds))

    def test_build_request(self):
        ident = self.take("a.md")[1]["id"]
        for more, code in (({}, "body"), ({"format": "html"}, "body"), ({"format": "html", "keep": False, "output": "x.html"}, "body"),
                           ({"format": "html", "keep": False, "file": "a.md"}, "body"), ({"format": "nothing", "keep": False}, "format"),
                           ({"format": "md", "keep": False}, "format"), ({"format": "html", "keep": False, "program": "sh"}, "program"),
                           ({"format": "html", "keep": False, "run": "../a"}, "run"), ({"format": "html", "keep": False, "run": ""}, "run"),
                           ({"format": "html", "keep": False, "run": 7}, "run")):
            with self.subTest(more):
                self.assertEqual(self.ask("POST", "/api/build", {"outside": ident, **more})[1]["code"], code)
        self.assertEqual(self.ask("POST", "/api/build", {"outside": "../a", "format": "html", "keep": False})[1]["code"], "no_outside")

    def made(self, ident, form):
        status, answer = self.ask("POST", "/api/build", {"outside": ident, "format": form, "keep": False})
        self.assertEqual(status, 202, answer)
        end = time.monotonic() + 120
        while self.core.job.running and time.monotonic() < end:
            time.sleep(.05)
        return self.core.job.state()

    def bytes_of(self, path):
        status, part = self.ask("GET", path)
        self.assertEqual(status, 200)
        with part.file:
            return part.name, part.file.read()

    @PANDOC
    def test_convert_download_save(self):
        self.core.outside_bytes = None
        ident = self.take("a.md", b"# A\n\n![p](img/p.png) ![gone](q.png)\n")[1]["id"]
        self.take("img/p.png", PNG, ident)
        sample = self.ask("GET", "/api/outside?sample=" + ident)[1]
        self.assertTrue(sample["text"].startswith("# A"))
        self.assertEqual(self.ask("GET", "/api/outside?sample=unknown")[0], 404)
        answer = self.made(ident, "html")
        self.assertTrue(answer["ok"], answer)
        self.assertEqual(answer["left_out"], {"missing": ["q.png"]})
        self.assertNotIn(str(self.top), json.dumps(answer))
        address = "/api/result?id=" + answer["result"]["id"]
        self.assertEqual(self.ask("GET", address + "&desktop=other")[0], 404)
        name, data = self.bytes_of(address + "&desktop=" + ident)
        self.assertEqual((name, data), self.bytes_of(address))
        self.assertEqual(name, "a.html")
        self.assertIn(b"data:image/png;base64", data)
        self.assertEqual(list(self.root.iterdir()), [])
        self.assertEqual(self.ask("DELETE", f"/api/outside?id={ident}")[0], 200)        # the result stays
        body = {"id": answer["result"]["id"], "output": "a.html"}
        self.assertEqual(self.ask("POST", "/api/result", body)[0], 200)
        self.assertEqual((self.root / "a.html").read_bytes(), data)
        self.assertEqual(self.ask("POST", "/api/result", body)[1]["code"], "exists")
        self.assertEqual(self.ask("POST", "/api/result", {**body, "output": "../b.html"})[0], 403)

    @PANDOC
    def test_result_with_pictures_as_zip(self):
        self.core.outside_bytes = None
        ident = self.take("a.md", b"![p](p.png)\n")[1]["id"]
        self.take("p.png", PNG, ident)
        answer = self.made(ident, "latex")
        self.assertTrue(answer["ok"], answer)
        self.assertIs(answer["result"]["zip"], True)
        name, data = self.bytes_of(f"/api/result?id={answer['result']['id']}&zip=1")
        self.assertEqual(name, "a.zip")
        self.assertEqual(self.bytes_of(f"/api/result?id={answer['result']['id']}&desktop={ident}")[0], name)
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            names = archive.namelist()
            self.assertEqual((names[0], len(names)), ("a.tex", 2))
            self.assertIn(names[1].encode(), archive.read("a.tex"))
            self.assertEqual(archive.read(names[1]), PNG)
        # a second download does not write into the first one, which is still on its way
        address = f"/api/result?id={answer['result']['id']}&zip=1"
        first = self.ask("GET", address)[1]
        self.assertEqual(self.bytes_of(address), ("a.zip", data))
        with first.file:
            self.assertEqual(first.file.read(), data)

    @PANDOC
    def test_failure_names_no_place(self):
        answer = self.made(self.take("a.md", b"\xff\xfe\x00bad")[1]["id"], "html")
        self.assertFalse(answer["ok"])
        self.assertIn("UTF-8", answer["error"]["message"])
        self.assertNotIn(str(self.top), json.dumps(answer))

    def test_over_http(self):
        self.core.outside_bytes = None
        server = Server(self.core, ROOT / "gui" / "web", "tok-123")
        thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
        thread.start()
        self.addCleanup(thread.join, 5)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        data = bytes(range(256)) * 8
        for headers, status in (({"Authorization": "Bearer tok-123"}, 201), ({}, 403), ({"Authorization": "Bearer tok-123", "Origin": "http://example.com"}, 403)):
            connection = http.client.HTTPConnection("127.0.0.1", server.server_address[1], timeout=30)
            connection.request("POST", "/api/outside?name=a.docx", body=data, headers=headers)
            response = connection.getresponse()
            response.read()
            connection.close()
            self.assertEqual(response.status, status, headers)
        self.assertEqual([path.read_bytes() for path in (self.top / "shared").rglob("a.docx")], [data])


if __name__ == "__main__":
    unittest.main()
