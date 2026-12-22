"""Diagrams written as code: ```dot, ```d2, ```mermaid (v3.26.16).

No Graphviz, D2 or Mermaid is needed: the tests put stand-ins for `dot`, `neato`, `d2`, `mmdc` and `rsvg-convert` first on
PATH, each of which writes a tiny valid picture and notes that it ran. What they check is what pdfmd does around the tool:
which format it asks for per output, the cache, the blocks left as code, the warnings.
"""

from __future__ import annotations

import os
import json
import shutil
import stat
import subprocess
import sys
import tempfile
import time
import unittest
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # tests/, for isolation_support
import isolation_support  # noqa: E402,F401  (the run's own cache, config and data folders: never the real ones)

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))
import pdfmd  # noqa: E402

os.environ["PDFMD_CONFIG"] = ""
os.environ["XDG_CONFIG_HOME"] = tempfile.mkdtemp(prefix="pdfmd-test-config-")
os.environ["APPDATA"] = os.environ["XDG_CONFIG_HOME"]

from pandoc_support import needs_pandoc  # noqa: E402

SVG = '<svg xmlns="http://www.w3.org/2000/svg" width="40" height="20" viewBox="0 0 40 20"><rect width="40" height="20" fill="#ccc"/></svg>'
PNG_BYTES = bytes.fromhex("89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c4890000000d49444154789c63f8ffff3f0005fe02fe"
                          "a735810000000049454e44ae426082")
PNG = "".join(f"\\{byte:03o}" for byte in PNG_BYTES)           # as printf writes it: no xxd or other program is needed
PDF = "%PDF-1.4\n1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj\n2 0 obj<</Type/Pages/Kids[3 0 R]/Count 1>>endobj\n" \
      "3 0 obj<</Type/Page/Parent 2 0 R/MediaBox[0 0 40 20]>>endobj\ntrailer<</Root 1 0 R>>\n%%EOF\n"

# Each stand-in writes what the real tool would, in the format it is asked for, and appends its name to ran.log.
PDF_LINE = PDF.replace("\n", "\\n")                              # one line for printf (it turns \n back into a newline)
GRAPHVIZ = """#!/bin/sh
echo "$0 $*" >> "$STUB_LOG"
while read -r _; do :; done
case "$1" in
  -Tsvg) printf '%s' '@SVG@' ;;
  -Tpng) printf '@PNG@' ;;
  -Tpdf) printf '%s' '@PDF@' ;;
  *) exit 1 ;;
esac
"""
SLEEP = f'"{sys.executable}" -c "import time; time.sleep(%d)"'          # the test PATH has no `sleep`
HANGING = f"""#!/bin/sh
echo "$0 $*" >> "$STUB_LOG"
exec {SLEEP % 60}
"""
FAILING = """#!/bin/sh
echo "$0 $*" >> "$STUB_LOG"
while read -r _; do :; done
echo "Error: syntax error in line 1" >&2
exit 1
"""
D2 = """#!/bin/sh
echo "d2 $*" >> "$STUB_LOG"
for last; do :; done
printf '%s' '@SVG@' > "$last"
"""
MERMAID = """#!/bin/sh
echo "mmdc $*" >> "$STUB_LOG"
while [ $# -gt 0 ]; do
  if [ "$1" = "-o" ]; then out="$2"; fi
  shift
done
case "$out" in
  *.png) printf '@PNG@' > "$out" ;;
  *.svg) printf '%s' '@SVG@' > "$out" ;;
  *.pdf) printf '%s' '@PDF@' > "$out" ;;
esac
"""
RSVG = """#!/bin/sh
echo "rsvg-convert $*" >> "$STUB_LOG"
while [ $# -gt 0 ]; do
  if [ "$1" = "-o" ]; then out="$2"; fi
  shift
done
case "$out" in
  *.png) printf '@PNG@' > "$out" ;;
  *) printf '%s' '@PDF@' > "$out" ;;
esac
"""
TYPST = """#!/bin/sh
echo "typst $*" >> "$STUB_LOG"
for last; do :; done
case "$last" in
  *.png) printf '@PNG@' > "$last" ;;
  *) printf '%s' '@PDF@' > "$last" ;;
esac
"""
RESVG = """#!/bin/sh
echo "resvg $*" >> "$STUB_LOG"
for last; do :; done
printf '@PNG@' > "$last"
"""
GRAPHVIZ, D2, MERMAID, RSVG, TYPST, RESVG = (script.replace("@SVG@", SVG).replace("@PNG@", PNG).replace("@PDF@", PDF_LINE)
                                          for script in (GRAPHVIZ, D2, MERMAID, RSVG, TYPST, RESVG))


# A stand-in whose PDF is a real one (the SVG through rsvg-convert), for a build that LaTeX or Typst really typesets.
REAL_GRAPHVIZ = """#!/bin/sh
echo "$0 $*" >> "$STUB_LOG"
while read -r _; do :; done
case "$1" in
  -Tsvg) printf '%s' '@SVG@' ;;
  -Tpdf) printf '%s' '@SVG@' | rsvg-convert -f pdf ;;
  *) exit 1 ;;
esac
""".replace("@SVG@", SVG)


def has(program: str) -> bool:
    return shutil.which(program) is not None


@unittest.skipUnless(has("pandoc") and sys.platform != "win32", "needs pandoc, and shell scripts as stand-ins for the tools")
class Diagrams(unittest.TestCase):
    def setUp(self):
        self.directory = Path(tempfile.mkdtemp(prefix="pdfmd-diagram-"))
        self.addCleanup(shutil.rmtree, self.directory, ignore_errors=True)
        self.stubs = self.directory / "stubs"
        self.stubs.mkdir()
        self.log = self.directory / "ran.log"
        self.log.write_text("", encoding="utf-8")
        self.cache = self.directory / "cache"
        # a PATH with Pandoc and the stand-ins only: no real dot, d2 or mmdc can answer
        self.bare = self.directory / "bare"
        self.bare.mkdir()
        (self.bare / "pandoc").symlink_to(shutil.which("pandoc"))
        # Keep font discovery cheap on macOS without exposing any real diagram tools or converters.
        if fontconfig := shutil.which("fc-list"):
            (self.bare / "fc-list").symlink_to(fontconfig)

    def install(self, **tools: str) -> None:
        for name, script in tools.items():
            path = self.stubs / name
            path.write_text(script, encoding="utf-8")
            path.chmod(path.stat().st_mode | stat.S_IEXEC)

    def provide(self, *programs: str) -> None:
        """Let the build see these real programs (the bare PATH has Pandoc only)."""
        for program in programs:
            link = self.bare / program
            if not link.exists():
                link.symlink_to(shutil.which(program))

    def run_pdfmd(self, *arguments: str, stubs: bool = True) -> subprocess.CompletedProcess:
        path = os.pathsep.join([str(self.stubs)] * stubs + [str(self.bare), os.path.dirname(sys.executable)])
        config = self.directory / "config.yaml"
        config.write_text("options: {soffice-timeout: 0}\n", encoding="utf-8")
        environment = {**os.environ, "PATH": path, "STUB_LOG": str(self.log),
                       "PDFMD_CONFIG": str(config), "XDG_CONFIG_HOME": os.environ["XDG_CONFIG_HOME"], "XDG_CACHE_HOME": str(self.cache),
                       "PDFMD_NO_PROMPT": "1", "PDFMD_NO_APP_PATHS": "1",
                       # the tools `pdfmd --install diagram` keeps are on pdfmd's own PATH: an empty data folder, or they answer for a missing dot
                       "XDG_DATA_HOME": str(self.directory / "data"), "LOCALAPPDATA": str(self.directory / "data")}
        environment.pop("PDFMD_STRICT", None)
        return subprocess.run([sys.executable, str(ROOT / "pdfmd.py"), *arguments], capture_output=True, text=True,
                              encoding="utf-8", cwd=self.directory, env=environment)

    def write(self, text: str, name: str = "doc.md") -> Path:
        path = self.directory / name
        path.write_text(text, encoding="utf-8")
        return path

    def ran(self) -> list[str]:
        calls = []
        for line in self.log.read_text(encoding="utf-8").splitlines():
            program, _, rest = line.partition(" ")
            calls.append((Path(program).name + " " + rest).strip())
        return calls

    def test_html_carries_the_picture_inside_the_file(self):
        self.install(dot=GRAPHVIZ)
        self.write("# D\n\n```dot\ndigraph { a -> b }\n```\n\nAfter.\n")
        done = self.run_pdfmd("doc.md", "-t", "html", "-o", "doc.html")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        html = (self.directory / "doc.html").read_text(encoding="utf-8")
        self.assertIn("data:image/svg+xml;base64,", html)
        self.assertNotIn("<pre", html)
        self.assertEqual(self.ran(), ["dot -Tsvg"])
        self.assertNotIn("WARN", done.stdout + done.stderr)

    def test_a_tool_that_never_answers_is_stopped_and_not_tried_again(self):
        self.install(dot=HANGING)
        self.write("---\ntitle: T\npdfmd-options:\n  diagram-timeout: 2\n---\n\n```dot\ndigraph { a -> b }\n```\n\n"
                   "```dot\ndigraph { c -> d }\n```\n")
        started = time.monotonic()
        done = self.run_pdfmd("doc.md", "-t", "html", "-o", "doc.html")
        self.assertLess(time.monotonic() - started, 40)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        text = done.stdout + done.stderr
        self.assertIn("diagram-timeout", text)
        self.assertEqual(sum("did not finish in 2 s" in line for line in text.splitlines()
                             if line.startswith("WARN")), 1)
        # Under load the timeout can stop the shell before it writes ran.log.
        # Either way there is at most one start and exactly one timeout warning.
        self.assertIn(self.ran(), [[], ["dot -Tsvg"]])
        html = (self.directory / "doc.html").read_text(encoding="utf-8")
        self.assertEqual(html.count("<pre"), 2)                                  # both stay as code
        self.assertFalse(list(self.cache.rglob("*.svg")))                        # a stopped run leaves nothing in the cache
        strict = self.run_pdfmd("doc.md", "-t", "html", "-o", "doc.html", "--strict")
        self.assertEqual(strict.returncode, 1)

    def test_a_hung_graphviz_is_not_asked_a_second_time_for_an_svg(self):
        self.install(dot=HANGING)
        self.write("---\ntitle: T\npdfmd-options:\n  diagram-timeout: 2\n---\n\n```dot\ndigraph { a -> b }\n```\n")
        done = self.run_pdfmd("doc.md", "-t", "docx", "-o", "doc.docx")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("diagram-timeout", done.stdout + done.stderr)
        calls = self.ran()           # Word wants a PNG, and the Word route runs Pandoc twice (so up to two calls); never the SVG fallback
        self.assertTrue(1 <= len(calls) <= 2 and all(call.startswith("dot -Tpng") for call in calls), calls)

    def test_zero_draws_no_diagram(self):
        self.install(dot=GRAPHVIZ)
        self.write("---\ntitle: T\npdfmd-options:\n  diagram-timeout: 0\n---\n\n```dot\ndigraph { a -> b }\n```\n")
        done = self.run_pdfmd("doc.md", "-t", "html", "-o", "doc.html")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("diagram-timeout", done.stdout + done.stderr)
        self.assertEqual(self.ran(), [])
        self.assertIn("<pre", (self.directory / "doc.html").read_text(encoding="utf-8"))

    def test_a_negative_number_is_no_limit_and_a_slow_tool_finishes(self):
        self.install(dot=GRAPHVIZ.replace("while read", SLEEP % 3 + "\nwhile read", 1))
        self.write("---\ntitle: T\npdfmd-options:\n  diagram-timeout: -1\n---\n\n```dot\ndigraph { a -> b }\n```\n")
        done = self.run_pdfmd("doc.md", "-t", "html", "-o", "doc.html")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("data:image/svg+xml;base64,", (self.directory / "doc.html").read_text(encoding="utf-8"))

    def test_a_drawing_is_kept_by_its_content(self):
        self.install(dot=GRAPHVIZ)
        self.write("---\ntitle: T\n---\n\n```dot\ndigraph { a -> b }\n```\n\n```{.dot}\ndigraph { a -> b }\n```\n")
        self.run_pdfmd("doc.md", "-t", "html", "-o", "doc.html")
        self.run_pdfmd("doc.md", "-t", "html", "-o", "doc.html")
        self.assertEqual(self.ran(), ["dot -Tsvg"])                              # twice in one file, twice in two builds
        self.write("```dot\ndigraph { b -> c }\n```\n")
        self.run_pdfmd("doc.md", "-t", "html", "-o", "doc.html")
        self.assertEqual(self.ran(), ["dot -Tsvg", "dot -Tsvg"])

    def test_a_cache_folder_named_like_markdown_still_works(self):
        # pdfmd hands the filters their folders in a metadata file, which Pandoc reads as Markdown: a folder named `_ab_`
        # (a temporary folder's random name can be one) lost its underscores and every diagram build failed (v3.33.331)
        cache = self.directory / "_ab_" / "x~y~z" / "cache"
        self.cache = cache
        self.install(dot=GRAPHVIZ, **{"rsvg-convert": RSVG})
        self.write("```dot\ndigraph { a -> b }\n```\n")
        done = self.run_pdfmd("doc.md", "-t", "latex", "-o", "doc.tex")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertEqual((self.directory / "doc.tex").read_text(encoding="utf-8").count(".pdf}"), 1)
        self.assertTrue(list(cache.rglob("*.pdf")))

    def test_metadata_file_strings_come_back_exactly(self):
        sys.path.insert(0, str(ROOT))
        import pdfmd  # noqa: F401  (puts lib/ on the path)
        from pdfmd_filters import literal
        names = ["_ab_", "x~y~z", "*star*", "a`b", "`edge`", "it's -- here...", "two  spaces", "[x](y)", "$x$", "C:/a_b_/c"]
        metadata = self.directory / "meta.json"
        metadata.write_text(json.dumps({f"k{index}": literal(name) for index, name in enumerate(names)}), encoding="utf-8")
        done = subprocess.run([shutil.which("pandoc"), "-f", "markdown", "-t", "json", "--metadata-file", str(metadata)],
                              input="", capture_output=True, text=True, encoding="utf-8", check=True)
        meta = json.loads(done.stdout)["meta"]
        for index, name in enumerate(names):
            with self.subTest(name=name):
                inlines = meta[f"k{index}"]["c"]
                self.assertEqual([item["t"] for item in inlines], ["Code"])
                self.assertEqual(inlines[0]["c"][1], name)

    def test_each_output_asks_for_its_own_format(self):
        self.install(dot=GRAPHVIZ, mmdc=MERMAID, d2=D2, **{"rsvg-convert": RSVG})
        self.write("```dot\ndigraph { a -> b }\n```\n\n```mermaid\ngraph LR; A --> B\n```\n\n```d2\nx -> y\n```\n")
        latex = self.run_pdfmd("doc.md", "-t", "latex", "-o", "doc.tex")
        self.assertEqual(latex.returncode, 0, latex.stdout + latex.stderr)
        tex = (self.directory / "doc.tex").read_text(encoding="utf-8")
        self.assertEqual(tex.count(".pdf}"), 3)                                  # PDF pictures for LaTeX
        calls = " ".join(self.ran())
        self.assertIn("dot -Tpdf", calls)
        self.assertIn("-o out.pdf", calls)
        self.assertIn("rsvg-convert -f pdf", calls)                              # D2 draws SVG; the PDF is converted from it
        self.log.write_text("", encoding="utf-8")
        typst = self.run_pdfmd("doc.md", "-t", "typst", "-o", "doc.typ")
        self.assertEqual(typst.returncode, 0, typst.stdout + typst.stderr)
        calls = " ".join(self.ran())
        self.assertIn("dot -Tsvg", calls)
        self.assertIn("-o out.png", calls)                                       # Mermaid's SVG is not drawn by Typst
        self.assertRegex((self.directory / "doc.typ").read_text(encoding="utf-8"), r"image\(\"[^\"]+\.svg\"")

    @unittest.skipUnless(has("rsvg-convert") and (has("lualatex") or has("typst")), "needs rsvg-convert and lualatex or typst")
    def test_a_pdf_that_is_really_typeset_carries_the_drawing(self):
        self.install(dot=REAL_GRAPHVIZ)
        self.provide("rsvg-convert", "lualatex", "typst", "kpsewhich")
        self.write('---\ntitle: T\n---\n\n# D\n\n```{.dot caption="A to B"}\ndigraph { a -> b }\n```\n')
        for engine in [name for name in ("lualatex", "typst") if has(name)]:
            done = self.run_pdfmd("doc.md", "-e", engine, "-o", f"{engine}.pdf")
            self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
            self.assertRegex(done.stdout, rf"OK    doc\.md > \S+(?:  in [\d.:]+(?: s)?)?  \({engine}\)")
            data = (self.directory / f"{engine}.pdf").read_bytes()
            self.assertTrue(data.startswith(b"%PDF-"))
            try:
                import pypdf
            except ImportError:
                continue
            text = pypdf.PdfReader(str(self.directory / f"{engine}.pdf")).pages[0].extract_text()
            self.assertIn("A to B", text)                                              # the figure and its caption are on the page

    def test_word_gets_png_pictures(self):
        self.install(dot=GRAPHVIZ)
        self.write("# D\n\n```dot\ndigraph { a -> b }\n```\n")
        done = self.run_pdfmd("doc.md", "-t", "docx", "-o", "doc.docx")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        with zipfile.ZipFile(self.directory / "doc.docx") as archive:
            self.assertTrue([name for name in archive.namelist() if name.startswith("word/media/")])
        self.assertEqual(self.ran(), ["dot -Tpng -Gdpi=192"])

    def test_flat_markdown_links_svg_and_leaves_mermaid_to_github(self):
        self.install(dot=GRAPHVIZ, mmdc=MERMAID)
        self.write("# D\n\n```dot\ndigraph { a -> b }\n```\n\n```mermaid\ngraph LR; A --> B\n```\n")
        done = self.run_pdfmd("doc.md", "--to", "gfm")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        text = (self.directory / "doc.gfm.md").read_text(encoding="utf-8")
        self.assertRegex(text, r"!\[\]\(doc\.gfm_files/[0-9a-f]{40}\.svg\)")
        self.assertRegex(text, r"(?m)^```\s*mermaid$")
        self.assertEqual(self.ran(), ["dot -Tsvg"])                              # mmdc never ran
        plain = self.run_pdfmd("doc.md", "--to", "txt")
        self.assertEqual(plain.returncode, 0, plain.stdout + plain.stderr)
        self.assertIn("digraph", (self.directory / "doc.txt").read_text(encoding="utf-8"))   # a text file keeps the source

    def test_a_missing_tool_leaves_the_block_with_one_warning(self):
        self.write("# D\n\n```dot\ndigraph { a -> b }\n```\n\n```dot\ndigraph { c -> d }\n```\n")
        done = self.run_pdfmd("doc.md", "-t", "html", "-o", "doc.html", stubs=False)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertEqual((done.stdout + done.stderr).count("`dot` is not installed"), 1)
        self.assertIn("brew install graphviz", done.stdout + done.stderr)
        self.assertIn("digraph", (self.directory / "doc.html").read_text(encoding="utf-8"))
        strict = self.run_pdfmd("doc.md", "-t", "html", "-o", "doc.html", "--strict", stubs=False)
        self.assertEqual(strict.returncode, 1)

    def test_a_diagram_that_does_not_parse_stays_code(self):
        self.install(dot=FAILING)
        self.write("```dot\ndigraph {\n```\n")
        done = self.run_pdfmd("doc.md", "-t", "html", "-o", "doc.html")
        self.assertEqual(done.returncode, 0)
        self.assertIn("a dot diagram could not be drawn", done.stdout + done.stderr)
        self.assertIn("<pre", (self.directory / "doc.html").read_text(encoding="utf-8"))

    def test_no_auto_diagrams(self):
        self.install(dot=GRAPHVIZ)
        self.write("```dot\ndigraph { a -> b }\n```\n")
        done = self.run_pdfmd("doc.md", "-t", "html", "-o", "doc.html", "--no-auto", "diagrams")
        self.assertEqual(self.ran(), [])
        self.assertIn("<pre", (self.directory / "doc.html").read_text(encoding="utf-8"))
        self.assertNotIn("WARN", done.stdout + done.stderr)

    def test_a_tools_own_chatter_stays_out_of_the_build_and_its_complaint_is_shown(self):
        # v3.28.33: D2 says "success: ..." on stderr every time it draws; what it says when it cannot is what helps
        noisy = '#!/bin/sh\necho "d2 $*" >> "$STUB_LOG"\nfor last; do :; done\nprintf \'%s\' \'' + SVG + '\' > "$last"\n' \
                'echo "success: successfully compiled in.d2 to $last in 4ms" >&2\n'
        self.install(d2=noisy, **{"rsvg-convert": RSVG})
        self.write("```d2\nx -> y\n```\n")
        done = self.run_pdfmd("doc.md", "-t", "html", "-o", "doc.html")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertNotIn("successfully compiled", done.stdout + done.stderr)
        self.assertIn("data:image/svg+xml;base64,", (self.directory / "doc.html").read_text(encoding="utf-8"))
        broken = '#!/bin/sh\necho "err: failed to compile in.d2: in.d2:1:3: unexpected token" >&2\nexit 1\n'
        self.install(d2=broken)
        self.write("```d2\nx -> \n```\n", "bad.md")
        done = self.run_pdfmd("bad.md", "-t", "html", "-o", "bad.html")
        self.assertEqual(done.returncode, 0)
        self.assertIn("a d2 diagram could not be drawn (err: failed to compile in.d2: in.d2:1:3: unexpected token)",
                      done.stdout + done.stderr)

    def test_graphviz_keeps_the_document_working_directory(self):
        script = GRAPHVIZ.replace('echo "$0 $*" >> "$STUB_LOG"',
                                 '[ -f diagram-local-marker ] || { echo "wrong diagram working directory" >&2; exit 1; }\n'
                                 'echo "$0 $*" >> "$STUB_LOG"')
        self.install(dot=script)
        (self.directory / "diagram-local-marker").write_text("local image stand-in", encoding="utf-8")
        self.write("```dot\ndigraph { a -> b }\n```\n")
        done = self.run_pdfmd("doc.md", "--to", "html", "-o", "doc.html")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertNotIn("could not be drawn", done.stdout + done.stderr)
        self.assertIn("data:image/svg+xml;base64,", (self.directory / "doc.html").read_text(encoding="utf-8"))

    def test_missing_svg_converters_name_the_reason_for_each_diagram(self):
        noisy = D2 + 'echo "success: successfully compiled in.d2 to out.svg in 4ms" >&2\n'
        svg_only = GRAPHVIZ.replace("-Tpdf) printf", "-Tpdf) exit 1 ;;\n  -Tnever) printf").replace(
            "-Tpng) printf", "-Tpng) exit 1 ;;\n  -Tnever2) printf")
        self.install(d2=noisy, dot=svg_only)
        self.write("```d2\nx -> y\n```\n\n```dot\ndigraph { a -> b }\n```\n")
        for target, extension, picture in (("latex", "tex", "PDF"), ("docx", "docx", "PNG")):
            with self.subTest(target=target):
                done = self.run_pdfmd("doc.md", "--to", target, "-o", "doc." + extension)
                self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
                warnings = [line for line in (done.stdout + done.stderr).splitlines() if line.startswith("WARN  diagram:")]
                self.assertEqual(len(warnings), 2, done.stderr)
                for tool, line in zip(("d2", "dot"), warnings):
                    self.assertIn("a " + tool + " diagram", line)
                    self.assertIn("no SVG-to-" + picture + " converter found", line)
                    self.assertIn("rsvg-convert", line)
                    self.assertIn("inkscape", line)
                    self.assertIn("Typst", line)
                    self.assertIn("resvg", line)
                    self.assertIn("--doctor", line)
                    self.assertNotIn("successfully compiled", line)
                if target == "latex":
                    self.assertIn("digraph", (self.directory / "doc.tex").read_text(encoding="utf-8"))
                else:
                    with zipfile.ZipFile(self.directory / "doc.docx") as archive:
                        self.assertIn("digraph", archive.read("word/document.xml").decode())

    def test_inkscape_fallback_still_draws_after_a_converter_failure(self):
        inkscape = RSVG.replace('if [ "$1" = "-o" ]; then out="$2"; fi',
                                'case "$1" in --export-filename=*) out="${1#*=}" ;; esac').replace(
                                    "rsvg-convert $*", "inkscape $*")
        self.install(d2=D2, inkscape=inkscape, **{"rsvg-convert": FAILING})
        self.write("```d2\nx -> y\n```\n")
        done = self.run_pdfmd("doc.md", "--to", "docx", "-o", "doc.docx")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertNotIn("could not be drawn", done.stdout + done.stderr)
        self.assertTrue(any(call.startswith("inkscape ") for call in self.ran()), self.ran())
        with zipfile.ZipFile(self.directory / "doc.docx") as archive:
            self.assertTrue(any(name.startswith("word/media/") for name in archive.namelist()))

    def test_a_dot_error_does_not_repeat_a_previous_d2_success(self):
        noisy = D2 + 'echo "success: successfully compiled in.d2 to out.svg in 4ms" >&2\n'
        self.install(d2=noisy, dot=FAILING)
        self.write("```d2\nx -> y\n```\n\n```dot\ninvalid\n```\n")
        done = self.run_pdfmd("doc.md", "--to", "html", "-o", "doc.html")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        warnings = [line for line in (done.stdout + done.stderr).splitlines() if line.startswith("WARN  diagram:")]
        self.assertEqual(len(warnings), 1, done.stderr)
        self.assertIn("a dot diagram", warnings[0])
        self.assertIn("syntax error in line 1", warnings[0])
        self.assertNotIn("successfully compiled", warnings[0])

    def test_an_installed_broken_converter_is_reported_as_a_conversion_failure(self):
        self.install(d2=D2, **{"rsvg-convert": FAILING})
        self.write("```d2\nx -> y\n```\n")
        done = self.run_pdfmd("doc.md", "--to", "docx", "-o", "doc.docx")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("SVG-to-PNG conversion failed", done.stdout + done.stderr)
        self.assertIn("rsvg-convert", done.stdout + done.stderr)
        self.assertNotIn("no SVG-to-PNG converter found", done.stdout + done.stderr)

    def test_a_graphviz_that_writes_only_svg_is_converted_for_a_pdf(self):
        # the WebAssembly Graphviz of `pdfmd --install diagram:dot` has no Cairo: -Tpdf fails, -Tsvg is converted
        svg_only = GRAPHVIZ.replace("  -Tpdf)", "  -Tpdf) exit 1 ;;\n  -Tnever)").replace("-Tpng) printf", "-Tpng) exit 1 ;;\n  -Tnever2) printf")
        self.install(dot=svg_only, **{"rsvg-convert": RSVG})
        self.write("```dot\ndigraph { a -> b }\n```\n")
        done = self.run_pdfmd("doc.md", "--to", "latex", "-o", "doc.tex")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertNotIn("could not be drawn", done.stdout + done.stderr)
        calls = self.ran()
        self.assertIn("dot -Tpdf", calls)
        self.assertIn("dot -Tsvg", calls)
        self.assertTrue(any(call.startswith("rsvg-convert") and "pdf" in call for call in calls), calls)
        self.assertIn("includegraphics", (self.directory / "doc.tex").read_text(encoding="utf-8"))


    def test_typst_and_resvg_convert_svg_images_and_both_diagram_languages(self):
        svg_only = GRAPHVIZ.replace("-Tpdf) printf", "-Tpdf) exit 1 ;;\n  -Tnever) printf").replace(
            "-Tpng) printf", "-Tpng) exit 1 ;;\n  -Tnever2) printf")
        managed = self.directory / "data" / "pdfmd" / "bin" / "typst"
        for converter in ("typst", "managed-typst", "resvg", "fallback"):
            self.install(d2=D2, dot=svg_only)
            for old in (self.stubs / "typst", self.stubs / "resvg", managed):
                if old.exists():
                    old.unlink()
            if converter == "typst":
                self.install(typst=TYPST)
            elif converter == "managed-typst":
                managed.parent.mkdir(parents=True, exist_ok=True)
                managed.write_text(TYPST, encoding="utf-8")
                managed.chmod(0o755)
            elif converter == "resvg":
                self.install(resvg=RESVG)
            else:
                self.install(typst=FAILING, resvg=RESVG)
            for target, extension in (("latex", "tex"), ("docx", "docx")):
                with self.subTest(converter=converter, target=target):
                    # Separate content and caches make every combination perform a fresh conversion.
                    (self.directory / "image.svg").write_text(SVG + f"<!--{converter}-{target}-->", encoding="utf-8")
                    self.log.write_text("", encoding="utf-8")
                    self.write("---\ntitle: SVG\npdfmd-options: {image-dpi: 144}\n---\n\n![image](image.svg)\n\n"
                               "```d2\nx -> " + converter + " target" + target + "\n```\n\n```dot\ndigraph { a -> " + converter + target + " }\n```\n")
                    done = self.run_pdfmd("doc.md", "--to", target, "-o", "doc." + extension)
                    self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
                    self.assertNotIn("could not be drawn", done.stdout + done.stderr)
                    self.assertNotIn("Could not convert image", done.stderr)
                    if target == "latex":
                        tex = (self.directory / "doc.tex").read_text(encoding="utf-8")
                        body = tex.split(r"\begin{document}", 1)[1]
                        self.assertEqual(body.count(r"\includegraphics"), 3, tex)
                    else:
                        with zipfile.ZipFile(self.directory / "doc.docx") as archive:
                            xml = archive.read("word/document.xml").decode()
                            self.assertNotIn("digraph", xml)
                            self.assertEqual(sum(name.endswith(".png") and name.startswith("word/media/")
                                                 for name in archive.namelist()), 3)
                            self.assertEqual(xml.count("<w:drawing>"), 3)
                    calls = self.ran()
                    self.assertTrue(any(call.startswith("typst compile") if converter in ("typst", "managed-typst") else call.startswith("resvg ")
                                        for call in calls), calls)

    def test_a_caption_and_an_id_make_a_figure(self):
        self.install(dot=GRAPHVIZ)
        self.write('---\ntitle: T\n---\n\n```{.dot #fig:flow caption="The *flow* of it" width=50%}\ndigraph { a -> b }\n```\n')
        done = self.run_pdfmd("doc.md", "-t", "html", "-o", "doc.html")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        html = (self.directory / "doc.html").read_text(encoding="utf-8")
        self.assertIn('<figure id="fig:flow"', html)
        self.assertIn("The <em>flow</em> of it</figcaption>", html)
        self.assertIn('width:50', html)

    def test_the_graphviz_engine_is_one_of_the_known_ones(self):
        self.install(dot=GRAPHVIZ, neato=GRAPHVIZ)
        self.write('---\ntitle: T\n---\n\n```{.dot engine=neato}\ngraph { a -- b }\n```\n\n```{.dot engine="rm -rf"}\ngraph { c -- d }\n```\n')
        self.run_pdfmd("doc.md", "-t", "html", "-o", "doc.html")
        self.assertEqual(sorted(self.ran()), ["dot -Tsvg", "neato -Tsvg"])

    def test_every_installed_graphviz_launcher_is_a_layout_engine(self):
        self.install(**{name: GRAPHVIZ for name in pdfmd.GRAPHVIZ_COMMANDS})
        self.write("---\ntitle: T\n---\n\n" + "".join(f"```{{.dot engine={name}}}\ngraph {{ a{number} -- b }}\n```\n\n"
                                                      for number, name in enumerate(pdfmd.GRAPHVIZ_COMMANDS)))
        self.run_pdfmd("doc.md", "-t", "html", "-o", "doc.html")
        self.assertEqual(sorted(self.ran()), sorted(f"{name} -Tsvg" for name in pdfmd.GRAPHVIZ_COMMANDS))

    def test_the_doctor_names_the_tools(self):
        self.install(dot=GRAPHVIZ)
        found = self.run_pdfmd("--doctor")
        self.assertIn("diagrams written as code", found.stdout)
        self.assertIn("Graphviz (dot)", found.stdout)
        none = self.run_pdfmd("--doctor", stubs=False)
        self.assertIn("nothing installed", none.stdout)

    def test_a_document_without_diagrams_is_untouched(self):
        self.install(dot=GRAPHVIZ)
        self.write("# D\n\n```python\nprint('dot')\n```\n\nA dot here.\n")
        self.run_pdfmd("doc.md", "-t", "html", "-o", "doc.html")
        self.assertEqual(self.ran(), [])

    @needs_pandoc(3, 1, 3)
    def test_a_real_graphviz_draws_when_there_is_one(self):
        dot = next((path for path in os.environ.get("PATH", "").split(os.pathsep)
                    if (Path(path) / "dot").is_file()), None)
        if dot is None or not has("dot"):
            self.skipTest("Graphviz is not installed")
        self.write("```dot\ndigraph { a -> b }\n```\n")
        environment = {**os.environ, "PDFMD_CONFIG": "", "XDG_CACHE_HOME": str(self.cache), "PDFMD_NO_PROMPT": "1"}
        done = subprocess.run([sys.executable, str(ROOT / "pdfmd.py"), "doc.md", "-t", "html", "-o", "doc.html"],
                              capture_output=True, text=True, encoding="utf-8", cwd=self.directory, env=environment)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("data:image/svg+xml;base64,", (self.directory / "doc.html").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
