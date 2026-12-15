"""A kit's front matter survives pdfmd's header files (v3.32.30, `headers_as_metadata`). Pandoc puts --include-in-header
files and `header-includes` in one template variable and the files win, so a LaTeX build with any header file of pdfmd's
lost what a Lua filter had put into `header-includes` (apa7's \\authorsnames: \\maketitle stopped in a partial build).
The approved paths go in a writer variable and two filters merge their contents with whatever the other filters added."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # tests/, for isolation_support
import isolation_support  # noqa: E402,F401  (the run's own cache, config and data folders: never the real ones)

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

os.environ["PDFMD_CONFIG"] = ""
os.environ["XDG_CONFIG_HOME"] = tempfile.mkdtemp(prefix="pdfmd-test-config-")
os.environ["APPDATA"] = os.environ["XDG_CONFIG_HOME"]

import pdfmd  # noqa: E402

OWN = ROOT / "lib" / "pdfmd_lua"
FILTER = 'function Meta(m)\n  local h = m["header-includes"] or pandoc.MetaList({})\n' \
         '  if pandoc.utils.type(h) ~= "List" then h = pandoc.MetaList({h}) end\n' \
         '  h[#h + 1] = pandoc.MetaBlocks({pandoc.RawBlock("latex", "\\\\usepackage{filteradded}")})\n' \
         '  m["header-includes"] = h\n  return m\nend\n'


class Command(unittest.TestCase):
    def header_files(self, command):
        arg = next(word for word in command if word.startswith("pdfmd-header-files="))
        return json.loads(arg.split("=", 1)[1])["files"]

    def test_header_files_become_metadata(self):
        cmd = ["pandoc", "a.md", "--pdf-engine=lualatex", "--include-in-header", "one.tex", "--lua-filter", "/kit/kit.lua",
               "--include-in-header=two.tex", "-o", "a.pdf"]
        out = pdfmd.headers_as_metadata(cmd)
        self.assertNotIn("--include-in-header", out)
        self.assertFalse([item for item in out if item.startswith("--include-in-header")])
        self.assertEqual(self.header_files(out), ["one.tex", "two.tex"])
        self.assertEqual(out[out.index("--lua-filter") + 1], str(OWN / "header_snap.lua"))     # before the kit's filter
        self.assertEqual(out[-2:], ["--lua-filter", str(OWN / "header_merge.lua")])             # after everything
        self.assertEqual(cmd[3], "--include-in-header")                                         # the caller's list is untouched

    def test_left_alone(self):
        header = ["--include-in-header", "one.tex"]
        for cmd in (
            ["pandoc", "a.md", "--pdf-engine=lualatex", "--lua-filter", "/kit/kit.lua"],                        # no header file
            ["pandoc", "a.md", "--pdf-engine=lualatex", *header],                                              # no filter of anybody else's
            ["pandoc", "a.md", "--pdf-engine=lualatex", *header, "--lua-filter", str(OWN / "calc.lua")],      # only pdfmd's own
            ["pandoc", "a.md", "--pdf-engine=typst", *header, "--lua-filter", "/kit/kit.lua"],                 # not LaTeX
            ["pandoc", "a.md", "--pdf-engine=context", *header, "--lua-filter", "/kit/kit.lua"],
            ["pandoc", "a.md", "-t", "html", *header, "--lua-filter", "/kit/kit.lua"],
        ):
            self.assertEqual(pdfmd.headers_as_metadata(cmd), cmd, cmd)

    def test_latex_targets(self):
        for target in (["-t", "latex"], ["--to=beamer"], ["--pdf-engine=xelatex"]):
            out = pdfmd.headers_as_metadata(["pandoc", "a.md", *target, "-H", "x.tex", "--lua-filter", "/kit/kit.lua"])
            self.assertEqual(self.header_files(out), ["x.tex"], target)


@unittest.skipUnless(shutil.which("pandoc"), "Pandoc is not installed")
class Pandoc(unittest.TestCase):
    def assert_header_refused(self, make_header, reason):
        with tempfile.TemporaryDirectory(prefix="pdfmd-bounded-header-") as folder:
            root = Path(folder)
            source = root / "a.md"
            header = root / "named.tex"
            source.write_text("---\npdfmd-header-file-1: named.tex\n"
                              "pdfmd-options: {header-max-kib: 1}\n---\n\nStill builds.\n", encoding="utf-8")
            with make_header(header):
                done = subprocess.run([sys.executable, str(ROOT / "scripts" / "pdfmd"), source.name,
                                       "--to", "latex", "--json", "--no-backup", "--no-markup"], cwd=root,
                                      capture_output=True, encoding="utf-8", timeout=30)
            self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
            tex = source.with_suffix(".tex").read_text(encoding="utf-8")
            self.assertIn("Still builds.", tex)
            self.assertNotIn("REFUSED HEADER", tex)
            warnings = [entry["message"] for entry in json.loads(done.stdout)["warnings"]
                        if entry["id"] == "header-file-unreadable"]
            self.assertEqual(len(warnings), 1, done.stdout + done.stderr)
            self.assertIn(header.name, warnings[0])
            self.assertIn(reason, warnings[0])
            if reason == "header-max-kib":
                self.assertIn("1 KiB, set by", warnings[0])
                self.assertIn(source.name, warnings[0])
                self.assertIn("Raise header-max-kib", warnings[0])

    def test_directory_and_oversized_headers_are_refused(self):
        from contextlib import contextmanager

        @contextmanager
        def directory(path):
            path.mkdir()
            yield

        @contextmanager
        def oversized(path):
            path.write_text("% REFUSED HEADER\n" * 100, encoding="utf-8")
            yield

        for make_header, reason in ((directory, "regular file"), (oversized, "header-max-kib")):
            with self.subTest(header=make_header.__name__):
                self.assert_header_refused(make_header, reason)

    @unittest.skipUnless(hasattr(os, "mkfifo"), "named FIFO files are unavailable on Windows")
    def test_fifo_header_is_refused(self):
        from contextlib import contextmanager

        @contextmanager
        def fifo(path):
            os.mkfifo(path)
            done = threading.Event()

            def unblock_reader():
                # If the old reader opens the FIFO, release it without a timeout.
                while not done.wait(0.05):
                    try:
                        fd = os.open(path, os.O_WRONLY | os.O_NONBLOCK)
                    except OSError:
                        continue
                    try:
                        with os.fdopen(fd, "wb") as stream:
                            stream.write(b"% REFUSED HEADER\n")
                    except BrokenPipeError:
                        pass
                    return

            writer = threading.Thread(target=unblock_reader)
            writer.start()
            try:
                yield
            finally:
                done.set()
                writer.join()

        self.assert_header_refused(fifo, "regular file")

    def test_document_header_paths_respect_the_tool_path_permission(self):
        with tempfile.TemporaryDirectory(prefix="pdfmd-header-policy-") as folder:
            root = Path(folder).resolve()
            project = root / "project"
            project.mkdir()
            outside = root / "outside.tex"
            outside.write_text("% OUTSIDE HEADER\n", encoding="utf-8")
            (project / "local.tex").write_text("% LOCAL HEADER\n", encoding="utf-8")
            paths = ["../outside.tex", outside.as_posix()]
            if os.name != "nt":
                (project / "link.tex").symlink_to(outside)
                paths.append("link.tex")
            config = root / "config"
            env = {**os.environ, "PDFMD_CONFIG": "off", "XDG_CONFIG_HOME": str(config), "APPDATA": str(config)}
            script = [sys.executable, str(ROOT / "scripts" / "pdfmd")]

            def build(value, *extra):
                (project / "a.md").write_text(f"---\npdfmd-header-file-1: {value!r}\n---\n\nText.\n", encoding="utf-8")
                done = subprocess.run([*script, "a.md", "--to", "latex", "-o", "a.tex", "--json", *extra],
                                      cwd=project, env=env, capture_output=True, encoding="utf-8")
                self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
                return done, (project / "a.tex").read_text(encoding="utf-8")

            self.assertIn("% LOCAL HEADER", build("local.tex")[1])
            for path in paths:
                with self.subTest(path=path):
                    done, tex = build(path)
                    self.assertNotIn("% OUTSIDE HEADER", tex)
                    self.assertIn("document-header-path", done.stdout)
                    for hint in ("allow-document-tool-paths", "--allow-document-limits tool-paths", "--trust"):
                        self.assertIn(hint, done.stderr)
            self.assertIn("% OUTSIDE HEADER", build("../outside.tex", "--allow-document-limits", "tool-paths")[1])
            done = subprocess.run([*script, "--trust", str(project)], cwd=project, env=env,
                                  capture_output=True, encoding="utf-8")
            self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
            self.assertIn("% OUTSIDE HEADER", build("../outside.tex")[1])

    def build(self, transform: bool) -> str:
        with tempfile.TemporaryDirectory(prefix="pdfmd-header-filters-") as folder:
            root = Path(folder)
            (root / "kit.lua").write_text(FILTER, encoding="utf-8")
            (root / "one.tex").write_text("\\usepackage{fromfile}\n", encoding="utf-8")
            (root / "packages-x.tex").write_text("\\usepackage{lastfile}\n", encoding="utf-8")
            (root / "a.md").write_text("---\nheader-includes: |\n  ```{=latex}\n  \\usepackage{fromyaml}\n  ```\n---\n\nText.\n",
                                       encoding="utf-8")
            cmd = ["pandoc", "a.md", "-s", "-t", "latex", "--lua-filter", "kit.lua",
                   "--include-in-header", "one.tex", "--include-in-header", "packages-x.tex", "-o", "a.tex"]
            if transform:
                cmd = pdfmd.headers_as_metadata(cmd)
            done = subprocess.run(cmd, cwd=root, capture_output=True, encoding="utf-8")
            self.assertEqual(done.returncode, 0, done.stderr)
            return (root / "a.tex").read_text(encoding="utf-8")

    def test_the_filters_header_reaches_the_preamble(self):
        self.assertNotIn("filteradded", self.build(transform=False))          # Pandoc as it is: the files win
        tex = self.build(transform=True)
        self.assertIn("\\usepackage{filteradded}", tex)
        self.assertIn("\\usepackage{fromfile}", tex)
        self.assertLess(tex.index("filteradded"), tex.index("lastfile"))        # in front of the packages header
        self.assertLess(tex.index("fromfile"), tex.index("lastfile"))
        self.assertEqual(tex.count("fromyaml"), 0)                              # pdfmd's header files carry that, not Pandoc

    def test_nothing_is_written_twice(self):
        tex = self.build(transform=True)
        for name in ("filteradded", "fromfile", "lastfile"):
            self.assertEqual(tex.count("\\usepackage{%s}" % name), 1, name)

    def test_a_header_file_with_crlf_line_ends_reaches_the_tex_with_lf_only(self):
        # Python writes pdfmd's own header files with CRLF on Windows (and a user's file may have them anywhere); the
        # merge filter reads them in binary mode, so every CR went into the raw block and Pandoc on Windows wrote
        # CR CR LF, a blank line after each header line once pdfmd read the .tex back. `--eol=lf` because Pandoc on
        # Windows writes CRLF by default (the PC audit saw the first version fail there): a CR left by the filter still shows
        with tempfile.TemporaryDirectory(prefix="pdfmd-crlf-header-") as folder:
            root = Path(folder)
            (root / "a.md").write_text("Body.\n", encoding="utf-8")
            (root / "k.lua").write_text("function Meta(m) return m end\n", encoding="utf-8")
            (root / "h.tex").write_bytes(b"\\usepackage{crlfone}\r\n\\newcommand{\\crlftwo}{x}\r\n")
            cmd = pdfmd.headers_as_metadata(["pandoc", "a.md", "--standalone", "--pdf-engine=lualatex", "--to", "latex",
                                             "-o", "a.tex", "--eol=lf", "--include-in-header", "h.tex", "--lua-filter", "k.lua"])
            self.assertTrue(any(word.startswith("pdfmd-header-files=") for word in cmd))
            done = subprocess.run(cmd, cwd=root, capture_output=True, encoding="utf-8", check=False)
            self.assertEqual(done.returncode, 0, done.stderr)
            data = (root / "a.tex").read_bytes()
            self.assertIn(b"\\usepackage{crlfone}\n\\newcommand{\\crlftwo}{x}\n", data)
            self.assertNotIn(b"\r", data)


if __name__ == "__main__":
    unittest.main()
