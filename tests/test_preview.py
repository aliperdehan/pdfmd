"""The preview at the space bar (gui/web/preview): its Markdown and its math run under node; the page itself, in the Mac's web view, is `pdfmdedit --smoke-preview`."""
from __future__ import annotations

import json
import plistlib
import re
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import isolation_support  # noqa: E402,F401

ROOT = Path(__file__).resolve().parent.parent
PREVIEW, MAC = ROOT / "gui" / "web" / "preview", ROOT / "gui" / "mac"
NODE = shutil.which("node")


class Settings(unittest.TestCase):
    def test_the_defaults_are_those_of_the_settings_window(self):
        defaults = json.loads((PREVIEW / "defaults.json").read_text(encoding="utf-8"))
        table = (MAC / "Sources" / "Settings" / "Settings.swift").read_text(encoding="utf-8")
        for key, value in defaults.items():
            with self.subTest(key=key):
                found = re.search(r'\((?:key: "%s"), value: "?([^",]*)"?,' % key, table)
                self.assertIsNotNone(found)
                self.assertEqual(found.group(1), value)
        self.assertEqual(set(re.findall(r'key: "(preview\w+)"', table)), {key for key in defaults if key.startswith("preview")})

    def test_the_extension_is_in_the_sandbox_and_named_after_the_app(self):
        info = plistlib.loads((MAC / "Preview" / "Info.plist").read_bytes())
        app = plistlib.loads((MAC / "Resources" / "Info.plist").read_bytes())
        self.assertTrue(info["CFBundleIdentifier"].startswith(app["CFBundleIdentifier"] + "."))
        self.assertEqual(info["NSExtension"]["NSExtensionAttributes"]["QLSupportedContentTypes"], ["net.daringfireball.markdown", "public.yaml"])
        rights = plistlib.loads((MAC / "Preview" / "ColophonPreview.entitlements").read_bytes())
        self.assertIs(rights["com.apple.security.app-sandbox"], True)
        self.assertEqual([right for right in rights if "write" in right], [])
        self.assertIn("default-src 'none'", (PREVIEW / "index.html").read_text(encoding="utf-8"))


@unittest.skipUnless(NODE, "needs node")
class Rendering(unittest.TestCase):
    def node(self, script, *words):
        head = "const {render} = require(process.argv[1] + '/markdown.js'), {mathml} = require(process.argv[1] + '/math.js'), assert = require('assert');\n"
        done = subprocess.run([NODE, "-e", head + script, str(PREVIEW), *words], stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8", timeout=60)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        return done.stdout

    def shown(self, cases, options="{}"):
        out = json.loads(self.node(f"process.stdout.write(JSON.stringify(JSON.parse(process.argv[2]).map(t => render(t, {options}))))", json.dumps([source for source, _ in cases])))
        for (source, expected), html in zip(cases, out):
            with self.subTest(source=source):
                self.assertEqual(html.replace("\n", " "), expected)

    def test_a_line(self):
        self.shown([
            ("**bold *both* x** and `a*b` it_is_so", "<p><strong>bold <em>both</em> x</strong> and <code>a*b</code> it_is_so</p>"),
            ("***both*** **a*b*c** *a**b**c* 2 * 3 * 4", "<p><em><strong>both</strong></em> <strong>a<em>b</em>c</strong> <em>a<strong>b</strong>c</em> 2 * 3 * 4</p>"),
            ("H~2~O x^2^ ~~no~~ ==m== a\\*b", "<p>H<sub>2</sub>O x<sup>2</sup> <del>no</del> <mark>m</mark> a*b</p>"),
            ("\"quoted\" *x*'s \"*y*\" a--b---c...", "<p>“quoted” <em>x</em>’s “<em>y</em>” a–b—c…</p>"),
            ("costs $5 and $6, see [@smith2020, p. 3]", "<p>costs $5 and $6, see <span class=\"cite\">[@smith2020, p. 3]</span></p>"),
            ("[a](b.md \"t\"){.c} [r][] [r]\n\n[r]: http://e.x", "<p><a title=\"b.md\">a</a> <a title=\"http://e.x\">r</a> <a title=\"http://e.x\">r</a></p>"),
            ("a  \nb\\\nc\nd", "<p>a<br> b<br>c d</p>"),
            ("text <!-- hidden --> x\\newline{}", "<p>text  x<code class=\"asis\" title=\"TeX\">\\newline{}</code></p>"),
            ("x[^1] y^[in *line*]\n\n[^1]: The note", "<p>x<sup class=\"note\">1</sup> y<sup class=\"note\">2</sup></p> <ol class=\"notes\"><li>The note</li><li>in <em>line</em></li></ol>"),
        ])
        self.shown([("a\nb", "<p>a<br> b</p>")], "{breaks: true}")

    def test_blocks(self):
        self.shown([
            ("# A *b* {#x .y}\n\nT\n===\n\n---", "<h1>A <em>b</em></h1> <h1>T</h1> <hr>"),
            ("Intro:\n- a\n- b\n    1. c", "<p>Intro:</p> <ul><li>a</li><li>b <ol><li>c</li></ol></li></ul>"),
            ("It passes (1) one,\n(2) two and\n3. three", "<p>It passes (1) one, (2) two and 3. three</p>"),
            ("1. a\n\n    more\n\n2. b", "<ol><li><p>a</p> <p>more</p></li><li><p>b</p></li></ol>"),
            ("- [ ] a\n- [x] b", "<ul><li class=\"task\"><span class=\"box\"></span>a</li><li class=\"task\"><span class=\"box done\"></span>b</li></ul>"),
            ("| a | b |\n|---|--:|\n| 1 | `x|y` |\n\n: Said *so* {#tbl:a}", "<div class=\"wide\"><table><caption>Said <em>so</em></caption><thead><tr><th>a</th><th class=\"right\">b</th></tr></thead>"
             "<tbody><tr><td>1</td><td class=\"right\"><code>x|y</code></td></tr></tbody></table></div>"),
            ("::: {.note title=\"T\"}\nin\n:::\n\n> [!tip]\n> b", "<section class=\"div\"><p class=\"name\">T</p><p>in</p></section> <section class=\"div\"><p class=\"name\">Tip</p><p>b</p></section>"),
            ("Term\n:   One *x*", "<dl><dt>Term</dt> <dd>One <em>x</em></dd> </dl>"),
            ("```c\na < b\n```\n\n    x", "<pre title=\"c\"><code>a &lt; b</code></pre> <pre><code>x</code></pre>"),
        ])

    def test_what_it_cannot_show_is_named_and_stands_as_written(self):
        as_written = "<figure class=\"unshown\"><figcaption>{}, as written</figcaption><pre><code>{}</code></pre></figure>"
        self.shown([
            ("+---+\n| a |\n+---+", as_written.format("A grid table", "+---+ | a | +---+")),
            ("\\begin{center}x\\end{center}", as_written.format("TeX", "\\begin{center}x\\end{center}")),
            ("::: {.csv file=\"a.csv\"}\n:::", as_written.format("A block pdfmd fills in (csv)", "::: {.csv file=&quot;a.csv&quot;} :::")),
            ("$$\\foo$$", as_written.format("Formula", "\\foo")),
            ("![Cap *x*](a%20b.png){width=3}", "<span class=\"picture\"><b>Picture</b> a b.png<br>Cap <em>x</em></span>"),
        ])

    def test_math_and_chemistry(self):
        self.node(r'''
const of = t => (mathml(t, true) || "none").replace(/<\/?math[^>]*>/g, "").replace(/ (mathvariant|stretchy|form|lspace|rspace|fence)="[^"]*"/g, "");
const same = (tex, expected) => assert.equal(of(tex), expected, tex);
same("\\frac12", "<mfrac><mn>1</mn><mn>2</mn></mfrac>");
same("x_i^2", "<msubsup><mi>x</mi><mi>i</mi><mrow><mn>2</mn></mrow></msubsup>");
same("k_\\text{B}", "<msub><mi>k</mi><mtext>B</mtext></msub>");
same("1{,}5", "<mn>1,5</mn>");
same("\\sum_{i}^n", "<munderover><mo>∑</mo><mi>i</mi><mrow><mi>n</mi></mrow></munderover>");
assert.equal(mathml("\\sum_i", false), "<math><msub><mo>∑</mo><mi>i</mi></msub></math>");
same("\\ce{SO4^2-}", "<mrow><mi>S</mi><msubsup><mi>O</mi><mrow><mn>4</mn></mrow><mrow><mn>2</mn><mo>−</mo></mrow></msubsup></mrow>");
same("\\ce{2H2O}", '<mrow><mn>2</mn><mspace width=".17em"></mspace><msub><mi>H</mi><mrow><mn>2</mn></mrow></msub><mi>O</mi></mrow>');
for (const t of ["\\ce{A ->[\\Delta] B}", "\\ce{^{14}_{6}C}", "\\ce{Fe^{3+}(aq) + e- <=> Fe^{2+}(aq)}", "\\left(\\frac{a}{b}\\right]", "\\begin{pmatrix} a & b \\\\ c & d \\end{pmatrix}", "\\begin{align}a &= b\\\\ c &= d\\end{align}", "\\hat{x}\\,\\mathbb{R}\\ \\mathrm{s^{-1}}", "\\xrightarrow[a]{b}", "f''(x)"]) assert.ok(mathml(t, true), t);
for (const t of ["\\foo", "x^", "a & b", "\\left(x", "{x", "\\frac{a}", "\\begin{tikzcd}\\end{tikzcd}", "\\text{$x$}", "\\".repeat(3), "{".repeat(1e5)]) assert.equal(mathml(t, true), null, t.slice(0, 20));
''')

    def test_nothing_of_a_document_becomes_html(self):
        # random texts from the signs that mean something: only the page's own tags come out, each one closed, and no attribute of the document's
        self.node(r'''
const parts = ["*", "**", "_", "`", "```", "$", "$$", "[", "]", "(", ")", "![", "](", "<", ">", "<b>", "</b>", "<script>", "<img src=x onerror=y>", "\" onclick=\"x", "&", "&lt;", "{", "}", "{.a title=\"", "|", "|---|", "\n", "\n\n", "\n- ", "\n1. ",
  "\n> ", "\n:::", "\n::: a", "    ", "#", "~", "^", "==", "\\", "\\begin{a}", "\\end{a}", "[^1]", "[^1]: ", "@k", "a", "b c", "\u00e9", "--", "\"", "'", ":", "\n: ", "<!--", "-->", "\\ce{", "\\frac", "+--+", "javascript:"];
let seed = 7; const next = n => (seed = (seed * 48271) % 2147483647) % n, single = new Set(["br", "wbr", "hr"]);
const known = new Set("h1 h2 h3 h4 h5 h6 p em strong code pre del sub sup mark b i u s small ins kbd samp q cite var abbr a span br wbr hr ul ol li dl dt dd blockquote section figure figcaption div table caption thead tbody tr th td math mrow mi mo mn mtext mspace mfrac msqrt mroot msub msup msubsup munder mover munderover mmultiscripts mprescripts mtable mtr mtd".split(" "));
for (let n = 0; n < 4000; n++) {
  let t = ""; for (let k = next(40) + 1; k; k--) t += parts[next(parts.length)];
  const html = render(t, { math: mathml }), open = [];
  for (const m of html.matchAll(/<(\/?)([A-Za-z0-9]*)([^>]*)>/g)) {
    assert.ok(known.has(m[2]), JSON.stringify(t) + " -> " + m[0]);
    assert.ok(/^( (class|title|type|start|width|minsize|maxsize|stretchy|fence|form|lspace|rspace|mathvariant|display|displaystyle|linethickness|accent)="[^"<]*")*$/.test(m[3]), JSON.stringify(t) + " -> " + m[0]);
    if (single.has(m[2])) continue;
    if (m[1]) assert.equal(open.pop(), m[2], JSON.stringify(t) + " -> " + html); else open.push(m[2]);
  }
  assert.deepEqual(open, [], JSON.stringify(t));
}
''')

    def test_a_long_run_of_one_sign_does_not_take_for_ever(self):
        self.node(r'''
for (const s of ["[", "![", "*a ", "**a", "_a_", "`a", "$a", "<a ", "<!--", ">", "~a", "==a", "{=", "- ", "a\n: b\n", "::: a\n", "|a", "\\begin{a}\n", " ", "#", "@a:"]) {
  const began = Date.now(); render(s.repeat(40000) + "x"); const took = Date.now() - began;
  assert.ok(took < 8000, JSON.stringify(s) + ": " + took + " ms");
}
''')


if __name__ == "__main__":
    unittest.main()
