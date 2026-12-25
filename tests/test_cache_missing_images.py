"""`--cache` with an image that is not there: its description takes its place, with Pandoc's warning, as without the cache."""
from __future__ import annotations

import base64
import json
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import time
import unittest
import zlib
from pathlib import Path
from unittest import mock
from urllib.parse import quote

sys.path.insert(0, str(Path(__file__).resolve().parent))  # tests/, for isolation_support
import isolation_support  # noqa: E402,F401  (the run's own cache, config and data folders: never the real ones)

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "lib"))
import pdfmd  # noqa: E402
from pdfmd_tex import failure, missing_images  # noqa: E402



def png(side=10) -> bytes:
    """A red picture, ``side`` pixels wide and high."""
    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", side, side, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress((b"\0" + b"\xc8\0\0" * side) * side)) + chunk(b"IEND", b""))


PNG = png()
WARNING = "[WARNING] Could not fetch resource {}: replacing image with description"
PANDOC = shutil.which("pandoc")


class Names(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory(prefix="pdfmd-missing-")
        self.addCleanup(scratch.cleanup)
        self.folder = Path(scratch.name).resolve()

    def test_a_tilde_in_the_name_that_an_engine_is_given(self):
        """On Windows with `/` between the folders: TeX would read `\\x` of `\\x\\string~y` as a command (tried with TeX Live 2026)."""
        for system, path, given in (("nt", r"C:\x~1\a~b.tex", r"C:/x\string~1/a\string~b.tex"), ("nt", r"C:\x\ab.tex", r"C:\x\ab.tex"),
                                    ("posix", "/x~1/a~b.tex", r"/x\string~1/a\string~b.tex"), ("posix", r"/x\y/a~b.tex", r"/x\y/a\string~b.tex")):
            with self.subTest(system=system, path=path), mock.patch.object(failure, "tex_argument", return_value=path), mock.patch.object(failure.os, "name", system):
                self.assertEqual(failure.tex_file_argument("any"), given)

    def test_a_file_in_the_folder_the_engine_runs_in(self):
        """MiKTeX's LuaLaTeX read `C:/x/com\\string~apple/paper.tex` as `C:/x/com/string` (GitHub's Windows job)."""
        for system, path, folder, given in (("nt", r"C:\com~apple\paper.tex", r"C:\com~apple", "./paper.tex"), ("nt", r"C:\x~1\a~b.tex", r"C:\x~1", r"./a\string~b.tex"),
                                            ("nt", r"C:\x~1\in\a.tex", r"C:\x~1", r"C:/x\string~1/in/a.tex"), ("nt", r"C:\x\a.tex", r"C:\x", r"C:\x\a.tex"),
                                            ("posix", "/com~apple/paper.tex", "/com~apple", r"/com\string~apple/paper.tex")):
            with self.subTest(system=system, path=path), mock.patch.object(failure, "tex_argument", str), mock.patch.object(failure.os, "name", system):
                self.assertEqual(failure.tex_file_argument(path, folder), given)

    def test_the_names_are_read_as_tex_reads_them(self):
        tex = (r"\pandocbounded{\includegraphics[keepaspectratio,alt={A [b] \} {c}}]{gone.png}} \includegraphics{a b.png}"
               r"\includegraphics*[width=1cm] {p\#q\%7B.png} \includesvg[keepaspectratio]{x.svg} \includegraphics[open{y.png}"
               r"\includegraphics{gone.png}")
        self.assertEqual(missing_images.image_names(tex), ["gone.png", "a b.png", "p#q%7B.png", "x.svg"])

    def test_what_each_engine_says(self):
        names = ["gone.png", "gone", "x.svg", "a" * 90 + ".png"]
        for log, found in (("! Package luatex.def Error: File `gone.png' not found: using draft setting.\n", {"gone.png"}),
                           ("! Package pdftex.def Error: File `gone.png' not found: using draft setting.\n", {"gone.png"}),
                           ("! LaTeX Error: File `gone' not found.\n", {"gone"}),
                           ("! Unable to load picture or PDF file 'gone.png'.\n", {"gone.png"}),
                           ("! Package svg Error: File `x.svg' is missing.\n", {"x.svg"}),
                           ("! LaTeX Error: File `some.sty' not found.\n", set()),
                           ("! Undefined control sequence.\nl.3 \\gone\n", set())):
            with self.subTest(log=log):
                self.assertEqual(missing_images.named_missing(log, names), found)
        line = f"! Package luatex.def Error: File `{names[-1]}' not found: using draft setting."
        wrapped = "\n".join(line[start:start + 79] for start in range(0, len(line), 79)) + "\n"
        self.assertEqual(missing_images.named_missing(wrapped, names), {names[-1]}, "TeX breaks long lines of its log")

    def test_what_latex_finds_is_not_missing(self):
        (self.folder / "figs").mkdir()
        (self.folder / "pic.png").write_bytes(PNG)
        (self.folder / "figs" / "deep.png").write_bytes(PNG)
        tex = "".join(r"\includegraphics{%s}" % name for name in ("pic", "gone.png", "deep.png", "other", "pic.png"))
        log = "! Package luatex.def Error: File `gone.png' not found: using draft setting.\n"
        with mock.patch.object(pdfmd, "which", lambda name: None):
            def missing(text=tex, env=None, log=log):
                return missing_images.missing(log, text, self.folder, env)
            self.assertEqual(missing(), ["gone.png", "deep.png", "other"])
            self.assertEqual(missing(r"\graphicspath{{x/}{figs/}}" + tex), ["gone.png", "other"])
            self.assertEqual(missing(env={"TEXINPUTS": f"{self.folder / 'figs'}{os.pathsep}"}), ["gone.png", "other"])
            env = {"TEXINPUTS": f"{self.folder / 'figs'}{os.pathsep}"}
            self.assertEqual(missing(r"\includegraphics{./deep.png}\includegraphics{./pic}\includegraphics{gone.png}", env),
                             ["./deep.png", "gone.png"], "TEXINPUTS is not searched for ./x")
            self.assertEqual(missing(log="! Undefined control sequence.\n"), [], "another failure is left alone")

    def test_a_picture_that_is_there_but_cannot_be_read_is_not_missing(self):
        (self.folder / "bad.png").write_bytes(b"no picture")
        log = "! Unable to load picture or PDF file 'bad.png'.\n"
        with mock.patch.object(pdfmd, "which", lambda name: None):
            self.assertEqual(missing_images.missing(log, r"\includegraphics{bad.png}", self.folder, None), [])

    @unittest.skipUnless(PANDOC, "needs Pandoc")
    def test_a_folder_that_tex_cannot_read_is_never_written(self):
        safe, unsafe = self.folder / "cache", self.folder / "x&y"
        for folder in (safe, unsafe, self.folder / "r%1"):
            folder.mkdir()
        (self.folder / "r%1" / "a.png").write_bytes(PNG)
        shared = mock.patch.object(pdfmd, "tex_export_cache", lambda *args, **options: unsafe)       # no better either
        shared.start()
        self.addCleanup(shared.stop)
        for cache in (safe, unsafe):
            done = subprocess.run([PANDOC, "-t", "latex", "--resource-path=" + os.pathsep.join((".", "r%1")),
                                   *missing_images.search_arguments(cache, self.folder, self.folder)], input="![](a.png)\n",
                                  cwd=self.folder, capture_output=True, encoding="utf-8", env={**os.environ})
            name, = missing_images.image_names(done.stdout)
            self.assertEqual(Path(name).parent, safe if cache == safe else Path("."), done.stdout + done.stderr)

    @unittest.skipUnless(PANDOC, "needs Pandoc")
    def test_the_filter_replaces_only_the_named_images_as_pandoc_does(self):
        text = "![Cap *it*](a%20b.png \"T\"){#fig:x}\n\n![Here](pic.png) and ![no](a%23b.png)\n"
        done = subprocess.run([PANDOC, "-f", "markdown", "-t", "latex", *missing_images.filter_arguments(["a b.png", "a#b.png"])],
                              input=text, capture_output=True, encoding="utf-8", env={**os.environ})
        self.assertEqual((done.returncode, done.stderr), (0, ""))
        before = r"\includegraphics{pic.png}\includegraphics{a b.png}\includegraphics{a\#b.png}\includegraphics{raw.png}"
        self.assertEqual(missing_images.warnings(["a b.png", "a#b.png", "raw.png"], before, done.stdout + r"\includegraphics{raw.png}"),
                         [WARNING.format("a b.png"), WARNING.format("a#b.png")])
        self.assertEqual(missing_images.image_names(done.stdout), ["pic.png"])
        self.assertIn(r"\caption{Cap \emph{it}}", done.stdout)
        self.assertEqual(missing_images.filter_arguments([]), [])


@unittest.skipUnless(PANDOC, "needs Pandoc")
class Builds(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory(prefix="pdfmd-missing-")
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name).resolve()
        self.work = self.root / "work"
        self.work.mkdir()
        (self.work / "pic.png").write_bytes(PNG)

    def build(self, text, engine, *options, code=0, name="doc.md"):
        if not shutil.which(engine):
            self.skipTest(f"needs {engine}")
        (self.work / name).write_text(text, encoding="utf-8")
        env = {**os.environ, "XDG_CONFIG_HOME": str(self.root / "config"), "XDG_CACHE_HOME": str(self.root / "cache"),
               "XDG_DATA_HOME": str(self.root / "data"), "PDFMD_CONFIG": "", "PDFMD_NO_PROMPT": "1"}
        # a machine without pdfmd's default fonts warns about them, which is not what these tests ask
        mute = "preferred-font-missing,main-font-missing,mono-font-missing"
        if "--mute" in options:
            at = options.index("--mute") + 1
            mute, options = f"{mute},{options[at]}", options[:at - 1] + options[at + 1:]
        done = subprocess.run([sys.executable, str(ROOT / "scripts" / "pdfmd"), name, "--cache", "-e", engine, "--no-stamp",
                               "--no-backup", "--mute", mute, *options], cwd=self.work, env=env, stdin=subprocess.DEVNULL, capture_output=True,
                              encoding="utf-8")
        self.assertEqual(done.returncode, code, done.stdout + done.stderr)
        return done

    def sides(self):
        """The width of every picture in the PDF, read without Pillow (pypdf's own `page.images` decodes them with it)."""
        if pdfmd.pypdf is None:
            self.skipTest("needs pypdf")

        empty = pdfmd.pypdf.generic.DictionaryObject()

        def within(holder):
            for item in holder.get("/Resources", empty).get_object().get("/XObject", empty).get_object().values():
                item = item.get_object()
                if item["/Subtype"] == "/Image":
                    yield int(item["/Width"])
                elif item["/Subtype"] == "/Form" and "/Resources" in item:
                    yield from within(item)
        return [side for page in pdfmd.pypdf.PdfReader(str(self.work / "doc.pdf")).pages for side in within(page)]

    def pictures(self):
        return len(self.sides())

    def check_two_missing(self, engine):
        done = self.build("# T\n\n![One](gone.png)\n\n![Here](pic)\n\nText ![two](figs/gone2) here.\n", engine)
        said = done.stdout + done.stderr
        self.assertEqual([line for line in said.splitlines() if "WARN" in line],
                         [WARNING.format("gone.png"), WARNING.format("figs/gone2")], said)
        self.assertEqual(said.count("DEFAULTS"), 1, said)
        self.assertEqual(self.pictures(), 1, "`pic` is pic.png for LaTeX")

    def test_two_missing_images_with_lualatex(self):
        self.check_two_missing("lualatex")

    def test_two_missing_images_with_xelatex(self):
        self.check_two_missing("xelatex")

    def test_two_missing_images_with_pdflatex(self):
        self.check_two_missing("pdflatex")

    def test_the_record_has_the_warning_and_not_the_first_failure(self):
        record = json.loads(self.build("![One](gone.png)\n", "pdflatex", "--json").stdout)
        degraded = [item["id"] for item in record["degraded"] if item["id"] != "font-substituted"]
        self.assertEqual((record["status"], degraded), ("degraded", ["asset-skipped"]), record)
        self.assertNotIn("not found", json.dumps(record))
        self.assertNotIn("Could not fetch", self.build("![One](gone.png)\n", "pdflatex", "--mute", "asset-skipped").stdout)
        self.assertIn("gone.png", self.build("![One](gone.png)\n", "pdflatex", "--strict", code=1).stdout)

    def test_pictures_whose_names_tex_cannot_read(self):
        marks = "%#{}^" + ("" if os.name == "nt" else '"\\')
        lines = []
        for number, mark in enumerate(marks):
            self.picture(f"work/a{mark}b.png", 21 + number)
            lines.append(f"![C](a{quote(mark)}b.png)")
        self.picture("work/a%20b.png", 40)
        lines += ["![in a line](a%2520b.png) here", "![no extension](a%23b)", f"![absolute]({quote((self.work / 'a%b.png').as_posix())})"]
        self.build("\n\n".join(lines) + "\n", "pdflatex", "--strict")
        self.assertEqual(set(self.sides()), {*range(21, 21 + len(marks)), 40})
        self.build("![C](a%25b.png)\n", "lualatex", "--strict")
        self.assertEqual(self.sides(), [21])

    def test_absolute_paths_that_tex_cannot_read(self):
        self.picture("work/a%b.png", 21)
        self.picture("work/a%b.x.png", 22)
        self.picture("work/q%#/in.png", 23)
        here = quote(self.work.as_posix())
        for name, side in (("a%b", 21), ("a%b.x", 22), ("q%#/in", 23), ("q%#/in.png", 23)):
            with self.subTest(name=name):
                self.build(f"![C]({here}/{quote(name)})\n", "pdflatex", "--strict")
                self.assertEqual(self.sides(), [side])
        for name in ("zz%b.png", "zz%b", "q%#/none.png"):
            with self.subTest(missing=name):
                said = self.build(f"![C]({here}/{quote(name)})\n\n![Here](pic.png)\n", "pdflatex").stdout
                self.assertEqual(said.count("Could not fetch resource"), 1, said)
                self.assertEqual(self.sides(), [10])
                self.build(f"![C]({here}/{quote(name)})\n", "pdflatex", "--strict", code=1)

    def test_other_names_stay_as_written(self):
        names = ("a b", "a~b", "a&b", "a_b", "a\u00e9b", "a$b")
        for name in names:
            self.picture(f"work/{name}.png", 21)
        done = subprocess.run([PANDOC, "-t", "latex", *missing_images.search_arguments(self.root / "cache", self.work, self.work)],
                              input="\n\n".join(f"![C]({quote(name)}.png)" for name in names), cwd=self.work,
                              capture_output=True, encoding="utf-8", env={**os.environ})
        self.assertNotIn("picture-", done.stdout)
        self.assertEqual(done.stdout.count("includegraphics"), len(names), done.stdout + done.stderr)

    def test_a_missing_picture_whose_name_tex_cannot_read(self):
        text = "![One](go%25ne.png)\n\n![Here](pic.png)\n"
        plain, cached = (json.loads(self.build(text, "pdflatex", "--json", switch).stdout) for switch in ("--no-cache", "--cache"))
        for key in ("degraded", "warnings"):
            self.assertEqual([(item["id"], item.get("message", item.get("text"))) for item in cached[key]],
                             [(item["id"], item.get("message", item.get("text"))) for item in plain[key]])
        self.build(text, "pdflatex", "--strict", code=1)
        self.assertNotIn("Could not fetch", self.build(text, "pdflatex", "--mute", "asset-skipped").stdout)
        self.assertEqual(self.build(text, "pdflatex").stdout.count("Could not fetch resource"), 1)
        self.assertEqual(self.sides(), [10])

    def test_documents_whose_names_tex_cannot_read(self):
        for name in ("100%.md", "a%20b.md", "a~b.md"):
            for location in ("global", "document"):
                with self.subTest(name=name, location=location):
                    self.build("![C](pic.png)\n", "pdflatex", "--strict", "-o", "doc.pdf", "--cache-location", location, name=name)
                    self.assertEqual(self.sides(), [10])

    def warned(self, text, engine, *options, code=0):
        said = self.build(text, engine, *options, code=code).stdout
        return [line.strip() for line in said.splitlines() if line.startswith("[WARNING]")]

    def test_pandocs_own_warnings_are_those_of_a_build_without_the_cache(self):
        text = ("---\nreferences:\n- {id: a, type: book, title: B}\n---\n\nText [@nokey], [@a].\n\n![One](gone.png)\n\n"
                "::: note\nopen\n")
        plain = self.warned(text, "pdflatex", "--no-cache")
        self.assertGreaterEqual(len(plain), 2, plain)          # an older Pandoc (3.1.3) says nothing of the open `:::`
        for run in ("first", "second, from the cache"):
            with self.subTest(run=run):
                # the lines of the hidden copy differ in nothing but its name
                cached = self.warned(text, "pdflatex")
                self.assertEqual([line.split(" at ")[0] for line in cached], [line.split(" at ")[0] for line in plain])
        self.assertIn("citation nokey not found", self.build(text, "pdflatex", "--strict", code=1).stdout)
        self.assertEqual(self.warned("Text ![Here](pic.png).\n", "pdflatex", "--strict"), [])

    def test_a_character_that_the_font_lacks(self):
        text = "---\nmainfont: lmroman10-regular.otf\n---\n\nText \u6f22 here.\n"
        options = ("--no-auto", "unicode")
        plain, cached = (self.warned(text, "lualatex", *options, switch) for switch in ("--no-cache", "--cache"))
        self.assertTrue(plain and all("Missing character" in line for line in plain), plain)
        self.assertEqual(set(cached), set(plain))
        both = [json.loads(self.build(text, "lualatex", *options, switch, "--json").stdout) for switch in ("--no-cache", "--cache")]
        self.assertEqual(*([item["id"] for item in record["degraded"]] for record in both))

    def test_the_decisions_are_printed_once_when_the_next_engine_takes_over(self):
        if not shutil.which("xelatex"):
            self.skipTest("needs xelatex")
        text = ("---\npdfmd-options: {column-estimate: measure}\n---\n\nText [@nokey] `\\ifdefined\\directlua\\nosuch\\fi`{=latex}.\n\n"
                "| a | b |\n|---|---|\n| long words | more |\n")
        done = self.build(text, "lualatex", "-e", "lualatex,xelatex")
        self.assertEqual([done.stdout.count(word) for word in ("DEFAULTS", "AUTO:", "citation nokey not found")], [1, 1, 1], done.stdout)
        said = self.build(text, "lualatex", "-e", "lualatex,xelatex", "--engine-fallback", "on", "--verbose").stdout
        lines = [line for line in said.splitlines() if line.startswith(("AUTO READER", "AUTO MARGIN", "AUTO MAINFONT"))]
        self.assertEqual(len(lines), len(set(lines)), lines)

    def test_another_error_is_reported_and_a_raw_image_is_not_replaced(self):
        bad = "\n```{=latex}\n\\badcommand\n```\n"
        for text, reason in ((bad, "Undefined control sequence"), (bad + "\n![One](gone.png)\n", "Undefined control sequence"),
                             ("![One](gone.png)\n" + bad, "Undefined control sequence"),
                             ("\\includegraphics{raw.png}\n\n![Here](pic.png)\n", "File `raw.png' not found")):
            with self.subTest(text=text):
                done = self.build(text, "pdflatex", code=1)
                self.assertIn(reason, done.stdout + done.stderr)
                self.assertNotIn("Could not fetch", done.stdout + done.stderr)

    def picture(self, name, side):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(png(side))

    def check_resource_path(self, engine):
        self.picture("img/in.png", 21)
        for text in ("![i](in.png)\n", "![i](in)\n"):
            with self.subTest(text=text):
                self.assertNotIn("Could not fetch", self.build(text, engine, "--resource-path=../img").stdout)
                self.assertEqual(self.sides(), [21])

    def test_the_resource_path_with_pdflatex(self):
        self.check_resource_path("pdflatex")

    def test_the_resource_path_with_lualatex(self):
        self.check_resource_path("lualatex")

    def test_the_resource_path_with_xelatex(self):
        self.check_resource_path("xelatex")

    def test_the_folders_of_the_resource_path_in_pandocs_order(self):
        self.picture("one/in.png", 21)
        self.picture("two words/in.png", 22)
        self.picture("a#b/in.png", 23)
        self.picture("work/in.png", 24)
        self.picture("work/sub/in.png", 25)
        (self.root / "defaults").mkdir()
        (self.root / "defaults" / "def.yaml").write_text('resource-path: ["../one"]\n', encoding="utf-8")
        for options, side in ((["--resource-path=../one"], 21), ([f"--resource-path={self.root / 'one'}"], 21),
                              (["--resource-path=" + os.pathsep.join(("../two words", "../one"))], 22),
                              (["--resource-path=../one", "--resource-path=../two words"], 22), (["--resource-path=../a#b"], 23),
                              (["--resource-path=" + os.pathsep.join((".", "../one"))], 24), (["--resource-path=sub"], 25),
                              (["--resource-path=../nowhere"], 24), ([], 24), (["--defaults=../defaults/def.yaml"], 21)):
            with self.subTest(options=options):
                self.build("![i](in.png)\n", "pdflatex", *options)
                self.assertEqual(self.sides(), [side])

    def test_the_document_beside_a_metadata_folder(self):
        self.picture("img/in.png", 21)
        self.picture("work/own.png", 22)
        self.picture("work/metadata/own.png", 23)
        (self.work / "metadata" / "metadata.yaml").write_text("lang: en\n", encoding="utf-8")
        text = "![i](own.png)\n\n![i](in.png)\n"
        self.build(text, "pdflatex", "--resource-path=../../img")
        self.assertEqual(self.sides(), [22, 21])
        self.build(text, "pdflatex", "--resource-path=" + os.pathsep.join((".", "../../img")))
        self.assertEqual(self.sides(), [23, 21])

    def test_a_name_that_starts_with_a_dot_beside_a_metadata_folder(self):
        # TeX searches no folder of its path for `./x` and `../x`: the engine's working folder is metadata/
        self.picture("img/a.png", 21)
        self.picture("work/own.png", 22)
        self.picture("work/two.png", 23)
        self.picture("work/metadata/two.png", 24)
        self.picture("work/img/a.png", 25)
        (self.work / "metadata" / "metadata.yaml").write_text("lang: en\n", encoding="utf-8")
        for text, sides in (("![a](../img/a.png)\n\n![b](./own.png)\n\n![c](./own)\n", {21, 22}), ("![d](./two.png)\n", {23})):
            with self.subTest(text=text):
                self.build(text, "pdflatex", "--strict")
                self.assertEqual(set(self.sides()), sides)

    def test_a_missing_name_that_starts_with_a_dot(self):
        self.picture("work/own.png", 22)
        self.picture("work/metadata/x.png", 24)
        (self.work / "metadata" / "metadata.yaml").write_text("lang: en\n", encoding="utf-8")
        said = self.build("![a](../gone.png)\n\n![b](./own.png)\n", "pdflatex").stdout
        self.assertIn(WARNING.format("../gone.png"), said)
        self.assertEqual(self.sides(), [22])

    def test_a_document_and_a_resource_folder_whose_names_tex_cannot_read(self):
        self.picture("work/r%1/a.png", 21)
        for mark in "#&$^{":
            with self.subTest(mark=mark):
                self.build(f"![C](a.png)\n\n![D]({self.data('image/png', png(22))})\n", "pdflatex", "--strict", "-o", "doc.pdf",
                           "--resource-path=" + os.pathsep.join((".", "r%1")), name=f"x{mark}y.md")
                self.assertEqual(self.sides(), [21, 22])

    def test_a_tilde_in_the_names_of_the_document_and_the_folders(self):
        """The engine reads its command line as TeX, where `~` is a space; in a picture's name LaTeX reads it as it stands.
        iCloud Drive's own folder is called `com~apple~CloudDocs`, and Windows' short names have one (RUNNER~1)."""
        self.work = self.root / "com~apple~CloudDocs"
        self.picture("com~apple~CloudDocs/r~1/a.png", 21)
        self.picture("com~apple~CloudDocs/b.png", 23)
        for engine in ("pdflatex", "lualatex", "xelatex"):
            with self.subTest(engine=engine):
                self.build(f"![C](a.png)\n\n![D]({self.data('image/png', png(22))})\n\n![E](b.png)\n", engine, "--strict", "-o", "doc.pdf",
                           "--resource-path=" + os.pathsep.join((".", "r~1")), name="a~b.md")
                self.assertEqual(self.sides(), [21, 22, 23])
                self.build("\\documentclass{article}\\usepackage{graphicx}\\begin{document}\\includegraphics{b.png}\\end{document}\n",
                           engine, "-o", "doc.pdf", name="paper.tex")
                self.assertEqual(self.sides(), [23])

    def test_a_missing_picture_beside_one_of_the_resource_path_and_a_changed_one(self):
        self.picture("img/in.png", 21)
        text = "![i](in.png)\n\n![g](gone.png)\n"
        said = self.build(text, "pdflatex", "--resource-path=../img").stdout
        self.assertEqual([line for line in said.splitlines() if "WARN" in line], [WARNING.format("gone.png")], said)
        self.assertEqual(self.sides(), [21])
        self.picture("img/in.png", 22)
        self.build(text, "pdflatex", "--resource-path=../img")
        self.assertEqual(self.sides(), [22])

    def data(self, kind, contents):
        return f"data:{kind};base64,{base64.b64encode(contents).decode()}"

    def check_data(self, engine):
        one, two, three, four = (self.data("image/png", png(side)) for side in (21, 22, 23, 24))
        text = (f"![One]({one})\n\nText ![two]({two}){{width=1cm}} and ![three][t].\n\n"
                f"| a |\n|---|\n| ![four]({four}) |\n\n[t]: {three}\n")
        self.build(text, engine, "--strict")
        self.assertEqual(sorted(self.sides()), [21, 22, 23, 24])

    def test_a_data_picture_with_pdflatex(self):
        self.check_data("pdflatex")

    def test_a_data_picture_with_lualatex(self):
        self.check_data("lualatex")

    def drawing(self, name, side=20):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(f'<svg xmlns="http://www.w3.org/2000/svg" width="{side}" height="{side}"><rect width="{side}" height="{side}"/></svg>',
                        encoding="utf-8")

    def forms(self):
        if pdfmd.pypdf is None:
            self.skipTest("needs pypdf")
        return sorted({round(float(item.get_object()["/BBox"][2])) for page in pdfmd.pypdf.PdfReader(str(self.work / "doc.pdf")).pages
                       for item in page["/Resources"].get("/XObject", {}).values() if item.get_object()["/Subtype"] == "/Form"})

    def check_svg_files(self, engine):
        if not shutil.which("rsvg-convert"):
            self.skipTest("needs rsvg-convert")
        self.drawing("work/here.svg", 20)
        self.drawing("img/there.SVG", 40)
        text = "![One](here.svg)\n\nText ![two](there.SVG){width=1cm} and ![three](./here.svg).\n"
        self.build(text, engine, "--strict", "--resource-path=" + os.pathsep.join((".", "../img")))
        self.assertEqual(self.forms(), [15, 30])

    def test_svg_files_with_pdflatex(self):
        self.check_svg_files("pdflatex")

    def test_svg_files_with_lualatex(self):
        self.check_svg_files("lualatex")

    def drawn(self, name, side, folder="svg-inkscape"):
        """What Inkscape leaves for the svg package: an SVG of ``side`` pixels as `NAME_svg-tex.pdf` and its TeX file."""
        if not shutil.which("rsvg-convert"):
            self.skipTest("needs rsvg-convert")
        self.drawing(f"work/{folder}/{name}-source.svg", side)
        made = self.work / folder / f"{name}_svg-tex.pdf"
        subprocess.run(["rsvg-convert", "-f", "pdf", "-o", str(made), str(made.with_name(f"{name}-source.svg"))], check=True)
        made.with_name(f"{name}_svg-tex.pdf_tex").write_text("\\includegraphics{%s/%s_svg-tex.pdf}" % (folder, name), encoding="utf-8")

    def test_the_documents_own_svg_commands_beside_a_markdown_svg(self):
        self.drawn("b", 60)
        self.drawing("work/a.svg", 20)
        self.drawing("work/b.svg", 60)
        (self.work / "own.tex").write_text("\\newcommand{\\own}{\\includesvg{b}}\n", encoding="utf-8")
        front = "---\nheader-includes: |\n  %s\n---\n\n![A](a.svg)\n\n"
        raw = "```{=latex}\n\\includesvg{b}\n```\n"
        for text, options, forms in (
                ("![A](a.svg)\n\n" + raw, [], [15, 45]), ("![A](a.svg)\n\nIn \\includesvg{b} line.\n", [], [15, 45]),
                (front % r"\newcommand{\pic}[1]{\includesvg{#1}}" + "\\pic{b}\n", [], [15, 45]),
                (front % r"\AtBeginDocument{\svgsetup{inkscapelatex=false}}", [], [15]),
                (front % r"\usepackage[inkscape=false]{svg}" + raw, [], [15, 45]),
                ("![A](a.svg)\n\n```{=latex}\n\\own\n```\n", ["-H", "own.tex"], [15, 45])):
            with self.subTest(text=text):
                self.build(text, "pdflatex", *options)
                self.assertEqual(self.forms(), forms)

    @unittest.skipUnless(shutil.which("rsvg-convert"), "needs rsvg-convert")
    def test_an_absolute_path_to_an_svg(self):
        self.drawing("img/plain.svg", 20)
        self.drawing("img/b c/Two.SVG", 40)
        folder = quote((self.root / "img").as_posix())
        for engine in ("pdflatex", "lualatex"):
            with self.subTest(engine=engine):
                self.build(f"![One]({folder}/plain.svg)\n\nText ![two]({folder}/b%20c/Two.SVG){{width=1cm}}.\n", engine, "--strict")
                self.assertEqual(self.forms(), [15, 30])
        self.drawn("plain", 60)                                     # Inkscape's drawing stays in use
        self.build(f"![One]({folder}/plain.svg)\n", "pdflatex")
        self.assertEqual(self.forms(), [45])

    def test_a_missing_svg_with_an_absolute_path(self):
        gone = quote((self.root / "gone.svg").as_posix())
        for text in (f"Text ![the words]({gone}) more.\n", f"![A caption]({gone})\n"):
            for engine in ("pdflatex", "lualatex"):
                with self.subTest(text=text, engine=engine):
                    self.assertIn(WARNING.format(gone), self.build(text, engine).stdout)

    @unittest.skipUnless(shutil.which("rsvg-convert"), "needs rsvg-convert")
    def test_a_finished_drawing_of_an_svg_from_the_resource_path(self):
        self.drawn("there", 60)
        self.drawing("img/there.svg", 20)
        self.drawing("r%1/there.svg", 20)
        raw = "\n```{=latex}\n\\includesvg{b}\n```\n"
        self.drawn("b", 80)
        self.drawing("work/b.svg", 80)
        self.build("![One](there.svg)\n" + raw, "pdflatex", "--resource-path=../img")
        self.assertEqual(self.forms(), [45, 60])
        self.build("![One](there.svg)\n", "pdflatex", "--resource-path=../r%1")
        self.assertEqual(self.forms(), [15], "TeX cannot read the folder, so the SVG is drawn")

    def linking(self, name, link):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text('<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" width="40" height="20">'
                        f'<image xlink:href="{link}" width="14" height="10"/></svg>', encoding="utf-8")

    def inner(self):
        """The widths of the pictures inside the drawings of the PDF."""
        if pdfmd.pypdf is None:
            self.skipTest("needs pypdf")
        found = []

        def look(resources):
            for item in resources.get("/XObject", {}).values():
                item = item.get_object()
                if item["/Subtype"] == "/Image":
                    found.append(item["/Width"])
                else:
                    look(item.get("/Resources", {}))
        for page in pdfmd.pypdf.PdfReader(str(self.work / "doc.pdf")).pages:
            look(page["/Resources"])
        return sorted(set(found))

    @unittest.skipUnless(shutil.which("rsvg-convert"), "needs rsvg-convert")
    def test_a_picture_inside_an_svg_file(self):
        self.picture("work/b.png", 21)
        self.picture("img/sub/c d.png", 22)
        self.linking("work/a.svg", "b.png")
        odd = "-x-y" if os.name == "nt" else "-x:y"          # neither an option nor an address
        self.linking(f"img/{odd}.svg", "sub/../sub/c%20d.png")
        self.build(f"![One](a.svg)\n\n![Two]({odd}.svg)\n", "pdflatex", "--strict", "--resource-path=" + os.pathsep.join((".", "../img")))
        self.assertEqual(len(self.inner()), 2, "each a little wider than its file, which depends on the converter")

    @unittest.skipUnless(shutil.which("rsvg-convert"), "needs rsvg-convert")
    def test_a_picture_that_the_converter_leaves_out_is_said(self):
        self.picture("img/b.png", 21)
        for link in ("../img/b.png", "gone.png", "http://example.org/b.png"):
            with self.subTest(link=link):
                self.linking("work/a.svg", link)
                said = self.build("![One](a.svg)\n\n![Two](a.svg)\n", "pdflatex").stdout
                self.assertEqual(said.count("svg-inner-picture"), 1, said)
                self.assertIn(link, said)
        for link in ("#part", "data:image/png;base64," + base64.b64encode(png(23)).decode()):
            self.linking("work/a.svg", link)
            self.assertNotIn("svg-inner-picture", self.build("![One](a.svg)\n", "pdflatex").stdout)

    def test_a_finished_drawing_in_the_folder_that_the_document_names(self):
        self.drawing("work/here.svg", 20)
        self.drawn("here", 60, "drawn")
        for load, setup in (("", r"\svgsetup{inkscapepath=drawn}"), ("", r"\svgsetup{inkscapelatex=true, inkscapepath = {drawn/}}"),
                            (r"\usepackage[inkscapepath=drawn]{svg}", "")):
            with self.subTest(setup=load + setup):
                self.build(f"---\nheader-includes: |\n  {load or chr(92) + 'usepackage{svg}'}\n  {setup}\n---\n\n![One](here.svg)\n", "pdflatex")
                self.assertEqual(self.forms(), [45])

    @unittest.skipUnless(shutil.which("rsvg-convert"), "needs rsvg-convert")
    def test_an_unchanged_svg_is_drawn_once(self):
        def made():
            return {path.name: path.stat().st_mtime_ns for path in (self.root / "cache").rglob("picture-*")}
        self.drawing("work/a.svg", 20)
        data = self.data("image/svg+xml", b'<svg xmlns="http://www.w3.org/2000/svg" width="30" height="30"><rect width="9" height="9"/></svg>')
        text = f"![One](a.svg)\n\n![Two]({data})\n\n![Three]({self.data('image/png', png(21))})\n"
        self.build(text, "pdflatex")
        first = made()
        self.assertEqual(len(first), 3)
        time.sleep(1.1)                              # a PDF holds its date in seconds
        self.build(text, "pdflatex")
        self.assertEqual(made(), first)
        self.drawing("work/a.svg", 40)
        self.build(text, "pdflatex")
        self.assertEqual(len(made()), 4)
        self.assertIn(30, self.forms())

    @unittest.skipUnless(shutil.which("rsvg-convert"), "needs rsvg-convert")
    def test_a_changed_picture_inside_an_unchanged_svg(self):
        text = "![One](one/a.svg)\n\n![Two](two/a.svg)\n"
        for folder, side in (("one", 21), ("two", 31)):
            self.linking(f"work/{folder}/a.svg", "b.png")
            self.picture(f"work/{folder}/b.png", side)
        self.build(text, "pdflatex")
        first = self.inner()
        self.assertEqual(len(first), 2, "the same SVG beside two pictures")
        self.picture("work/two/b.png", 51)
        time.sleep(1.1)
        self.build(text, "pdflatex")
        self.assertEqual((len(self.inner()), max(self.inner()) > max(first)), (2, True))
        self.assertEqual(len(list((self.root / "cache").rglob("picture-*"))), 2)

    @unittest.skipUnless(shutil.which("rsvg-convert"), "needs rsvg-convert")
    def test_the_svg_package_is_loaded_only_for_a_document_that_uses_it(self):
        self.drawing("work/a.svg", 20)
        for text, wanted in (("![A](a.svg)\n", False), ("![A](a.svg)\n\n```{=latex}\n% \\includesvg{b}\n```\n", False),
                             ("![A](a.svg)\n\n```{=latex}\n\\iffalse\\includesvg{b}\\fi\n```\n", True)):
            with self.subTest(text=text):
                self.build(text, "pdflatex")
                tex, = (self.root / "cache").rglob("doc.tex")
                self.assertEqual("\\usepackage{svg}" in tex.read_text(encoding="utf-8"), wanted)

    def test_an_svg_that_inkscape_has_drawn_stays_its_own(self):
        self.drawing("work/here.svg", 20)
        self.drawn("here", 60)
        self.build("![One](here.svg)\n", "pdflatex")
        self.assertEqual(self.forms(), [45])

    @unittest.skipIf(os.name == "nt", "a folder of links to the tools")
    def test_an_svg_that_nothing_converts_stops_as_without_the_cache(self):
        tools = self.root / "tools"
        tools.mkdir()
        for name in ("pandoc", "pdflatex", "kpsewhich"):
            if shutil.which(name):
                (tools / name).symlink_to(shutil.which(name))
        self.drawing("img/there.svg")
        with mock.patch.dict(os.environ, {"PATH": f"{tools}:/usr/bin:/bin"}):
            if shutil.which("rsvg-convert"):
                self.skipTest("rsvg-convert is one of the system's own tools")
            for options in ([], ["--no-cache"]):
                done = self.build("![One](there.svg)\n", "pdflatex", "--resource-path=../img", *options, code=1)
                self.assertIn("svg Error", done.stdout + done.stderr)

    def test_an_svg_data_picture(self):
        svg = b'<svg xmlns="http://www.w3.org/2000/svg" width="20" height="20"><text y="15">Zq</text></svg>'
        said = self.build(f"![One]({self.data('image/svg+xml', svg)})\n", "pdflatex").stdout
        self.assertEqual("data-image" in said, not shutil.which("rsvg-convert"), said)
        if shutil.which("rsvg-convert") and pdfmd.pypdf is not None:
            page = pdfmd.pypdf.PdfReader(str(self.work / "doc.pdf")).pages[0]
            self.assertIn("/XObject", page["/Resources"])

    def test_a_data_picture_that_latex_cannot_show_is_said_once(self):
        address = self.data("image/gif", b"GIF89a")
        text = f"![One]({address})\n\n![Two]({address})\n\n![g](gone.png)\n"
        said = self.build(text, "pdflatex").stdout
        self.assertEqual(said.count("data-image"), 1, said)
        self.assertIn(WARNING.format("gone.png"), said)
        self.assertIn("data-image", self.build(text, "pdflatex", "--strict", code=1).stdout)
        record = json.loads(self.build(f"![One]({address})\n", "pdflatex", "--json").stdout)
        self.assertIn("data-image", json.dumps(record))


if __name__ == "__main__":
    unittest.main()
