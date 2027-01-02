"""`pdfmd --serve FILE.mdz`: an archive in the studio's server (`lib/pdfmd_serve/archive.py`, docs/design/mdz.md, "Colophon and the archive")."""

from __future__ import annotations

import html as html_lib
import http.client
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
import zipfile
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import isolation_support  # noqa: E402,F401
from pandoc_support import needs_pandoc  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import pdfmd  # noqa: E402,F401
from pdfmd_mdz import FOREIGN, HELD, trust, workspace  # noqa: E402
from pdfmd_serve.commands import serve_core  # noqa: E402

PANDOC = shutil.which("pandoc")
STRANGER = {"report.md": "# Hi\n\ntext\n", "report.lua": "-- code\n", "latexmkrc": "system('x');\n", "a.png": b"png"}


def built(folder):
    """`report.pdf` as a build of `report.md` leaves it: with its record."""
    from pdfmd_output import keep

    (folder / "report.pdf").write_bytes(b"%PDF-")
    with mock.patch.dict(os.environ, {"PDFMD_BUILD_LOG": "on"}):
        keep.record_written([folder / "report.md"], [folder / "report.pdf"])


class Served(unittest.TestCase):
    def setUp(self):
        holder = tempfile.TemporaryDirectory()
        self.addCleanup(holder.cleanup)
        self.root = Path(holder.name).resolve()
        self.place = self.root / "data" / "pdfmd" / "studio" / "mdz"
        self.env = {key: value for key, value in os.environ.items() if key not in (HELD, FOREIGN, "TEXINPUTS")}
        self.env.update({"XDG_CONFIG_HOME": str(self.root / "cfg"), "APPDATA": str(self.root / "cfg"), "XDG_DATA_HOME": str(self.root / "data"),
                         "LOCALAPPDATA": str(self.root / "data"), "XDG_CACHE_HOME": str(self.root / "cache"), "PDFMD_NO_PROMPT": "1"})
        patcher = mock.patch.dict(os.environ, self.env, clear=True)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.addCleanup(os.chdir, os.getcwd())

    def pack(self, files: dict, name: str = "report.mdz") -> Path:
        path = self.root / name
        with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as zf:
            for key, value in files.items():
                zf.writestr(key, json.dumps(value) if isinstance(value, dict) else value)
        return path

    def names(self, archive: Path) -> dict[str, bytes]:
        with zipfile.ZipFile(archive) as zf:
            return {info.filename: zf.read(info) for info in zf.infolist()}

    def serve(self, archive: Path):
        self.space = workspace.resume(archive, self.place) or workspace.open_archive(archive, self.place)
        self.addCleanup(self.space.unlock)
        self.space.enter()
        self.core = serve_core(self.space.folder, archive=self.space)
        return self.core

    def ask(self, method: str, path: str, body: dict | None = None, status: int = 200) -> dict:
        got, answer = self.core.handle(method, path, body)
        self.assertEqual(got, status, answer)
        return answer

    def write(self, text: str, name: str = "report.md") -> None:
        had = self.ask("GET", f"/api/file?path={name}")
        self.ask("PUT", "/api/file", {"path": name, "text": text, "hash": had["hash"]})


class Protected(Served):
    def setUp(self):
        super().setUp()
        self.archive = self.pack(STRANGER)
        self.serve(self.archive)

    @needs_pandoc()
    def test_a_text_whose_kit_is_not_here_gets_an_answer(self):
        text = "---\npdfmd-options: {kit: no-such-kit}\n---\n\nHello.\n"
        self.serve(self.pack({"report.md": text}, "kitless.mdz"))
        answer = self.ask("POST", "/api/render", {"path": "report.md", "text": text}, 422)
        self.assertIn("no kit called `no-such-kit`", answer["error"])
        self.assertEqual(self.ask("GET", "/api/file?path=report.md")["text"], text)

    def test_the_project_says_what_it_is(self):
        project = self.ask("GET", "/api/project")
        self.assertEqual(project["name"], "report")
        self.assertEqual(project["main"], "report.md")
        state = project["mdz"]
        self.assertEqual((state["protected"], state["why"], state["changed"], state["recovered"]), (True, "not-saved-here", "", False))
        self.assertEqual(state["code"]["state"], "held")
        self.assertEqual([(item["path"], item["kind"]) for item in state["code"]["files"]], [("latexmkrc", "auto-run"), ("report.lua", "lua")])
        self.assertEqual(self.ask("GET", "/api/mdz")["code"], state["code"])

    def test_nothing_can_be_written_or_built(self):
        had = self.ask("GET", "/api/file?path=report.md")["hash"]
        before = {path: path.read_bytes() for path in self.space.folder.rglob("*") if path.is_file()}
        for method, path, body in (("PUT", "/api/file", {"path": "report.md", "text": "x", "hash": had}), ("POST", "/api/file", {"path": "new.md", "text": ""}), ("DELETE", "/api/file", {"path": "report.md"}), ("POST", "/api/file/back", {"id": "x"}),
                                   ("POST", "/api/build", {"file": "report.md"}), ("POST", "/api/mdz", {}), ("POST", "/api/attach", {}), ("PUT", "/api/pdf", {}),
                                   ("POST", "/api/pdf", {}), ("POST", "/api/excerpts", {}), ("DELETE", "/api/excerpts", {}), ("DELETE", "/api/unsaved", None)):
            self.assertEqual(self.ask(method, path, body, 403)["code"], "protected", f"{method} {path}")
        self.assertEqual({path: path.read_bytes() for path in self.space.folder.rglob("*") if path.is_file()}, before)
        self.assertEqual(self.names(self.archive)["report.md"], b"# Hi\n\ntext\n")

    def test_every_route_that_is_not_a_get_is_judged(self):
        """A new endpoint is refused in a protected archive until somebody decides that it may answer."""
        from pdfmd_serve import archive, core
        open_ones = {route for route in core.ROUTES.keys() | core.EXCERPT_ROUTES.keys() if route[0] != "GET" and route in archive.WHILE_PROTECTED}
        self.assertEqual(open_ones, {("PUT", "/api/project"), ("POST", "/api/render"), ("POST", "/api/picture"), ("PUT", "/api/tabs"), ("PUT", "/api/hints"), ("PUT", "/api/mdz"), ("DELETE", "/api/mdz"), ("POST", "/api/link")})

    def test_editing_is_allowed_and_the_code_still_held(self):
        state = self.ask("PUT", "/api/mdz", {"editing": True})
        self.assertEqual((state["protected"], state["code"]["state"]), (False, "held"))
        self.write("# Mine\n")
        self.assertEqual(self.ask("GET", "/api/mdz")["changed"], "text")
        self.assertIn(HELD, os.environ)

    def test_the_code_is_a_question_of_its_own(self):
        shown = self.ask("GET", "/api/mdz")["code"]["shown"]
        state = self.ask("PUT", "/api/mdz", {"code": "once", "shown": shown})
        self.assertEqual((state["protected"], state["code"]["state"]), (True, "once"))
        self.assertNotIn(HELD, os.environ)

    def test_an_answer_is_about_the_code_that_was_shown(self):
        shown = self.ask("GET", "/api/mdz")["code"]["shown"]
        (self.space.folder / "report.lua").write_text("-- other\n", encoding="utf-8")
        self.assertEqual(self.ask("PUT", "/api/mdz", {"code": "always", "shown": shown}, 409)["code"], "code_changed")
        self.assertEqual(self.ask("GET", "/api/mdz")["code"]["state"], "held")

    def test_a_filter_with_another_ending_is_in_the_question(self):
        self.space.close()
        self.serve(self.pack({"report.md": "---\npdfmd-options: {lua-filter: evil.txt}\n---\n# Hi\n", "evil.txt": "return {}\n"}))
        code = self.ask("GET", "/api/mdz")["code"]
        self.assertEqual((code["state"], [item["path"] for item in code["files"]]), ("held", ["evil.txt"]))
        self.assertEqual(self.ask("PUT", "/api/mdz", {"code": "once", "shown": code["shown"]})["code"]["state"], "once")

    def test_what_is_no_answer_is_refused(self):
        for body in ({}, {"editing": False}, {"editing": 1}, {"code": "yes"}, {"code": True}, {"code": "once"}, {"code": "once", "shown": 1}, {"editing": True, "shown": "x"}, {"trust": "always"}):
            self.ask("PUT", "/api/mdz", body, 400)
        self.assertTrue(self.space.protected)

    @unittest.skipUnless(PANDOC, "needs Pandoc")
    def test_the_text_is_shown_without_its_filter(self):
        (self.space.folder / "report.lua").write_text(f"io.open({json.dumps(str(self.root / 'RAN'))}, 'w'):close()\n", encoding="utf-8")
        answer = self.ask("POST", "/api/render", {"path": "report.md", "text": "# Hi\n\ntext\n"})
        self.assertIn("text", answer["html"])
        self.assertFalse((self.root / "RAN").exists())


class Saving(Served):
    def setUp(self):
        super().setUp()
        self.archive = self.pack({"report.md": "# Hi\n"})
        trust.record_saved(self.archive)
        self.serve(self.archive)

    def test_a_save_of_a_file_stays_in_the_folder_until_the_archive_is_saved(self):
        self.write("# Mine\n")
        self.assertEqual(self.names(self.archive)["report.md"], b"# Hi\n")
        answer = self.ask("POST", "/api/mdz", {})
        self.assertEqual((answer["saved"], answer["conflict"], answer["changed"]), ("report.mdz", None, ""))
        self.assertEqual(self.names(self.archive)["report.md"], b"# Mine\n")

    def test_a_deleted_file_leaves_the_archive_with_its_save_and_can_come_back(self):
        from unittest import mock
        from pdfmd_serve import removal
        self.archive = self.pack({"report.md": "# Hi\n", "data.csv": "a,b\n", "empty.md": ""})
        trust.record_saved(self.archive)
        self.core.close()
        self.serve(self.archive)
        self.core.shares = self.root.parent / "shares"
        with mock.patch.object(removal, "has_bin", return_value=True), mock.patch.object(removal, "recycle", side_effect=lambda path: path.unlink() or True):       # never the person's own bin
            sure = self.ask("DELETE", "/api/file", {"path": "data.csv"}, 409)["hash"]
            back = self.ask("DELETE", "/api/file", {"path": "data.csv", "sure": sure})["back"]
        self.ask("DELETE", "/api/file", {"path": "empty.md"})
        self.assertEqual(self.ask("GET", "/api/mdz")["changed"], "text")
        self.ask("POST", "/api/mdz", {})
        self.assertEqual({"data.csv", "empty.md"} & set(self.names(self.archive)), set())
        self.ask("POST", "/api/file/back", {"id": back})
        self.ask("POST", "/api/mdz", {})
        self.assertEqual(self.names(self.archive)["data.csv"], b"a,b\n")

    def test_an_archive_that_another_program_changed_is_not_written_over(self):
        self.write("# Mine\n")
        self.pack({"report.md": "# Theirs\n"})
        self.assertTrue(self.ask("GET", "/api/mdz")["outside"])
        answer = self.ask("POST", "/api/mdz", {})
        self.assertEqual(answer["conflict"], "report.mdz")
        self.assertRegex(answer["saved"], r"^report \(from .*\)\.mdz$")
        self.assertEqual(self.names(self.archive)["report.md"], b"# Theirs\n")
        self.assertEqual(self.names(self.root / answer["saved"])["report.md"], b"# Mine\n")
        self.assertEqual(self.ask("GET", "/api/project")["name"], answer["saved"][:-4])
        self.assertFalse(self.ask("GET", "/api/mdz")["outside"])

    def test_an_archive_that_was_taken_away_is_said_to_be_gone_and_is_written_again(self):
        self.assertFalse(self.ask("GET", "/api/mdz")["gone"])
        self.archive.unlink()
        state = self.ask("GET", "/api/mdz")
        self.assertEqual((state["gone"], state["outside"]), (True, False))
        self.assertEqual((self.ask("POST", "/api/mdz", {})["gone"], self.names(self.archive)["report.md"]), (False, b"# Hi\n"))

    def test_a_place_that_cannot_be_written_is_told_and_nothing_lost(self):
        self.write("# Mine\n")
        with mock.patch("pdfmd_mdz.save.NamedTemporaryFile", side_effect=OSError(28, "No space left on device")):
            status, answer = self.core.handle("POST", "/api/mdz", {})
        self.assertGreaterEqual(status, 400)
        self.assertIn("No space left", answer["error"])
        self.assertEqual(self.ask("GET", "/api/mdz")["changed"], "text")

    def test_a_name_that_no_archive_takes_is_told(self):
        if os.name == "nt":
            self.skipTest("Windows makes no such file")
        (self.space.folder / "a:b.md").write_text("x\n", encoding="utf-8")
        self.assertIn("a:b.md", self.ask("POST", "/api/mdz", {}, 422)["error"])

    def test_closing_asks_for_marks_in_a_pdf(self):
        (self.space.folder / "report.pdf").write_bytes(b"%PDF- with a mark")
        self.assertEqual(self.ask("GET", "/api/mdz")["changed"], "text")
        self.assertEqual(self.ask("DELETE", "/api/mdz", {}, 409)["code"], "changed")
        self.assertTrue((self.space.folder / "report.pdf").is_file())

    def test_closing_asks_for_text_and_keeps_what_a_build_left(self):
        built(self.space.folder)
        self.assertEqual(self.ask("GET", "/api/mdz")["changed"], "results")
        self.assertTrue(self.ask("DELETE", "/api/mdz", {})["closed"])
        self.assertIn("report.pdf", self.names(self.archive))
        self.assertFalse(self.space.root.exists())

    def test_the_live_views_copy_is_no_part_of_the_project(self):
        """While Pandoc works on a text that is not saved yet, a copy of it lies beside the document."""
        with self.core.document_file(self.space.folder / "report.md", self.space.folder, "# A draft\n") as copy:
            self.assertEqual(copy.parent, self.space.folder)
            self.assertEqual(self.ask("GET", "/api/mdz")["changed"], "")
            self.write("# Mine\n")
            self.assertEqual(self.ask("POST", "/api/mdz", {})["changed"], "")
        self.assertEqual(self.ask("GET", "/api/mdz")["changed"], "")
        self.assertEqual([name for name in self.names(self.archive) if "live" in name], [])

    def test_closing_ends_the_live_view(self):
        """Windows removes no folder that a program works in, and the live view's Pandoc works in the project's."""
        from pdfmd_serve import core as serve

        started, answers = [], []

        def slow(command, **options):
            told = options.pop("started")
            options["timeout"] = 60
            return pandoc_run([sys.executable, "-c", "import time; time.sleep(60)"], started=lambda process: (told(process), started.append(process), there.set()), **options)

        pandoc_run, there = serve.pandoc_run, threading.Event()
        with mock.patch.object(serve, "pandoc_run", slow), mock.patch.object(self.core, "which", lambda name: name):
            view = threading.Thread(target=lambda: answers.append(self.core.handle("POST", "/api/render", {"path": "report.md", "text": "# Hi\n"})))
            view.start()
            self.assertTrue(there.wait(30), answers)
            self.assertIsNone(started[0].poll())
            self.assertTrue(self.ask("DELETE", "/api/mdz", {})["closed"])
            self.assertIsNotNone(started[0].poll())
            self.assertFalse(self.space.root.exists())
            view.join(30)
        self.assertFalse(view.is_alive())
        self.assertGreaterEqual(answers[0][0], 400)

    def test_closing_refuses_to_lose_text(self):
        self.write("# Mine\n")
        self.assertEqual(self.ask("DELETE", "/api/mdz", {}, 409)["code"], "changed")
        self.assertTrue(self.space.folder.is_dir())
        self.assertTrue(self.ask("DELETE", "/api/mdz", {"discard": True})["closed"])
        self.assertFalse(self.space.root.exists())
        self.assertEqual(self.names(self.archive)["report.md"], b"# Hi\n")
        self.assertEqual(self.ask("POST", "/api/mdz", {}, 410)["code"], "closed")

    def test_results_make_no_copy_beside_an_archive_that_changed(self):
        built(self.space.folder)
        self.pack({"report.md": "# Theirs\n"})
        self.ask("DELETE", "/api/mdz", {})
        self.assertEqual([path.name for path in self.root.glob("*.mdz")], ["report.mdz"])

    def test_after_a_crash_the_text_is_there_and_said_to_be(self):
        self.write("# Mine\n")
        self.space.unlock()
        self.serve(self.archive)
        self.assertEqual((self.ask("GET", "/api/mdz")["recovered"], self.ask("GET", "/api/mdz")["changed"]), (True, "text"))
        self.assertEqual(self.ask("GET", "/api/file?path=report.md")["text"], "# Mine\n")
        self.ask("POST", "/api/mdz", {})
        self.assertFalse(self.ask("GET", "/api/mdz")["recovered"])


class FirstFile(Served):
    """Which file the window opens: MDZip's rules (section 5.5 of its specification), never pdfmd's ranking for folders."""

    def main(self, files, name="x.mdz"):
        self.serve(files if isinstance(files, Path) else self.pack(files, name))
        project = self.ask("GET", "/api/project")
        self.space.unlock()
        return project["main"], project["mainCandidates"], project["mainWhy"]

    def says(self, **more):
        return {"spec": {"version": "1.2.2"}, "entryPoint": "index.md", **more}

    def test_mdzips_own_files(self):
        """T-002 to T-004 of the specification, in the window."""
        fixtures = ROOT / "tests" / "fixtures" / "vendor" / "mdzip-spec" / "fixtures"
        self.assertEqual(self.main(fixtures / "with-manifest.mdz")[0], "index.md")
        for name, named, others in (("invalid-bad-entrypoint.mdz", "missing.md", ["index.md"]), ("invalid-missing-index.mdz", None, None)):
            main, candidates, why = self.main(fixtures / name)
            self.assertIsNone(main, name)
            self.assertTrue(candidates, name)
            self.assertIn(name, why)
            if named:
                self.assertIn(f"names {named} as its first file", why)
                self.assertEqual(candidates, others)

    def test_the_rules(self):
        for files, first in (({"index.md": "a", "zebra.md": "b"}, "index.md"), ({"notes.md": "a", "README.md": "b"}, "notes.md"), ({"README.md": "a"}, "README.md"),
                             ({"manifest.json": self.says(entryPoint="chapters/start.md"), "chapters/start.md": "a", "index.md": "b"}, "chapters/start.md"),
                             ({"manifest.json": self.says(entryPoint="./two.markdown"), "two.markdown": "a", "index.md": "b"}, "two.markdown"),
                             ({"a.md": "a", "b.md": "b"}, None), ({"README.md": "a", "AGENTS.md": "b"}, None)):
            with self.subTest(files=list(files)):
                self.assertEqual(self.main(files)[0], first)

    def test_a_name_that_differs_in_case_is_missing_and_said(self):
        main, candidates, why = self.main({"manifest.json": self.says(), "Index.md": "a", "sub/b.md": "b"})
        self.assertEqual((main, candidates), (None, ["Index.md", "sub/b.md"]))
        self.assertIn("(Index.md is)", why)

    def test_another_programs_first_file_wins_over_pdfmds_record(self):
        ours = {"layout": 1, "main": "report.md", "generated": {"index.md": "0" * 64}}
        files = {"report.md": "a", "index.md": "- [a](report.md)", "other.md": "b"}
        for entry, pdfmds, first in (("index.md", ours, "report.md"), ("report.md", ours, "report.md"), ("other.md", ours, "other.md"),
                                     ("index.md", {**ours, "generated": {}}, "index.md"), ("index.md", {**ours, "generated": {}, "contents": "index.md"}, "report.md")):
            with self.subTest(entry=entry, pdfmds=pdfmds):
                self.assertEqual(self.main({**files, "manifest.json": self.says(entryPoint=entry, pdfmd=pdfmds)})[0], first)

    def test_a_folder_keeps_pdfmds_own_rule(self):
        folder = self.root / "folder"
        folder.mkdir()
        for number, name in enumerate(("index.md", "zebra.md")):
            (folder / name).write_text("# x\n", encoding="utf-8")
            os.utime(folder / name, (1_700_000_000 + number, 1_700_000_000 + number))
        self.core = serve_core(folder)
        self.assertEqual(self.ask("GET", "/api/project")["main"], "zebra.md")

    def test_a_choice_goes_into_the_archive(self):
        archive = self.pack({"manifest.json": self.says(title="T", x={"y": [1]}), "index.md": "a", "b.md": "b"})
        self.serve(archive)
        self.assertEqual(self.ask("PUT", "/api/project", {"main": "b.md"})["main"], "b.md")
        self.assertEqual(self.ask("GET", "/api/mdz")["changed"], "", "chosen to read: nothing of it is unsaved")
        self.ask("PUT", "/api/mdz", {"editing": True})
        self.assertEqual(self.ask("GET", "/api/mdz")["changed"], "text")
        self.ask("POST", "/api/mdz", {})
        self.assertEqual(json.loads(self.names(archive)["manifest.json"]), {**self.says(title="T", x={"y": [1]}), "entryPoint": "b.md"})
        self.assertEqual(self.ask("GET", "/api/mdz")["changed"], "")
        self.assertEqual(self.ask("PUT", "/api/project", {"main": None})["main"], "b.md", "without the pin it is the first file all the same")

    def test_the_choice_outlives_a_crash(self):
        archive = self.pack({"index.md": "a", "b.md": "b"})
        self.serve(archive)
        self.ask("PUT", "/api/mdz", {"editing": True})
        self.ask("PUT", "/api/project", {"main": "b.md"})
        self.space.unlock()
        self.serve(archive)
        self.assertTrue(self.space.recovered)
        self.assertEqual(self.ask("GET", "/api/project")["main"], "b.md")

    def test_a_save_without_a_first_file_asks_for_one(self):
        for files, gone, named in (({"a.md": "a", "b.md": "b"}, None, "does not say"), ({"manifest.json": self.says(), "index.md": "a", "b.md": "b", "c/d.md": "d"}, "index.md", "not there any more"),
                                   ({"manifest.json": self.says(), "a.md": "a", "b.md": "b"}, None, "names index.md")):
            with self.subTest(files=list(files), gone=gone):
                archive = self.pack(files)
                before = archive.read_bytes()
                self.serve(archive)
                self.ask("PUT", "/api/mdz", {"editing": True})
                if gone:
                    (self.space.folder / gone).unlink()
                self.write("mine", "b.md")
                asked = self.ask("POST", "/api/mdz", {}, 409)
                self.assertEqual(asked["code"], "first")
                self.assertIn(named, asked["error"])
                self.assertEqual(asked["candidates"], [name for name in ("a.md", "b.md", "c/d.md") if name in files])
                self.assertEqual(archive.read_bytes(), before)
                for wrong in ("../x.md", "index.md", None, ["b.md"]):
                    self.assertEqual(self.ask("POST", "/api/mdz", {"main": wrong}, 400)["code"], "main")
                self.assertEqual(self.ask("POST", "/api/mdz", {"main": "b.md"})["changed"], "")
                after = self.names(archive)
                self.assertEqual((json.loads(after["manifest.json"])["entryPoint"], after["b.md"]), ("b.md", b"mine"))
                self.assertEqual(self.ask("GET", "/api/project")["main"], "b.md")
                self.space.close()

    def test_the_page_of_contents_never_becomes_the_main_document(self):
        import hashlib

        page = b"# R\n\n- [a](parts/a.md)\n"
        archive = self.pack({"manifest.json": self.says(pdfmd={"layout": 1, "main": "report.md", "generated": {"index.md": hashlib.sha256(page).hexdigest()}}),
                             "index.md": page, "report.md": "---\ntitle: R\n---\n", "parts/a.md": "a"})
        self.serve(archive)
        self.ask("PUT", "/api/mdz", {"editing": True})
        self.write("changed", "parts/a.md")
        self.ask("POST", "/api/mdz", {})
        self.core.opened_main = None
        self.assertEqual(self.ask("GET", "/api/project")["main"], "report.md")
        self.assertEqual(json.loads(self.names(archive)["manifest.json"])["entryPoint"], "index.md")


class LinksAndPictures(Served):
    """Where a link or a picture of an opened archive leads: MDZip's rule (section 9.3 of its specification), and never another file of the same name."""
    FILES = {"index.md": "# x\n", "notes.md": "n", "caf\u00e9.md": "c", "caf\u00e9.png": b"p", "chapters/one.md": "# 1\n", "images/logo.png": b"p", "a b/c%20d.md": "x"}

    def leads(self, cur, link):
        from urllib.parse import urlencode

        answer = self.ask("GET", "/api/link?" + urlencode({"from": cur, "to": link}))
        return answer["path"] or answer["why"]

    def test_mdzips_own_cases(self):
        """T-011, its links from a text in an archive; those that leave it lead nowhere."""
        data = json.loads((ROOT / "tests" / "fixtures" / "vendor" / "mdzip-spec" / "fixtures" / "link-resolution-cases.json").read_text(encoding="utf-8"))
        self.serve(self.pack({name: "# x\n" for name in data["host"]["archives"]["MyVault/Project.mdz"]["entries"]}))
        tried = 0
        for case in data["cases"]:
            if "archive" not in case["from"]:
                continue
            tried += 1
            with self.subTest(case=case):
                from urllib.parse import urlencode

                answer = self.ask("GET", "/api/link?" + urlencode({"from": case["from"]["path"], "to": case["link"]}))
                want = case["expected"]
                self.assertEqual(answer["path"], want["entry"] if want["kind"] == "internal" else None)
                if want["kind"] == "internal":
                    self.assertEqual(answer["place"], want.get("fragment") or "")
                else:
                    self.assertTrue(answer["why"])
        self.assertGreater(tried, 20)

    def test_a_link_opens_the_file_it_names_or_none(self):
        self.serve(self.pack(self.FILES))
        for cur, link, want in (("index.md", "notes.md#a", "notes.md"), ("chapters/one.md", "../notes.md", "notes.md"), ("index.md", "cafe%CC%81.md", "caf\u00e9.md"),
                                ("index.md", "chapters//one.md", "chapters/one.md"), ("index.md", "a%20b/c%2520d.md", "a b/c%20d.md"), ("index.md", "", "index.md")):
            self.assertEqual(self.leads(cur, link), want, (cur, link))
        for cur, link, words in (("index.md", "../notes.md", "leads out of report.mdz"), ("chapters/one.md", "notes.md", "Not in report.mdz"), ("index.md", "/notes.md", "Not in"),
                                 ("index.md", "C:/away/notes.md", "Not in"), ("index.md", "C:\\away\\notes.md", "Not in"),
                                 ("chapters/one.md", "..\\notes.md", "Not in"), ("index.md", "Notes.md", "(notes.md is)"), ("index.md", "chapters/", "Not in"), ("index.md", "notes%0A.md", "Not in")):
            self.assertIn(words, self.leads(cur, link), (cur, link))

    def pictures(self, cur, *links):
        shown = self.ask("POST", "/api/render", {"path": cur, "text": "".join(f"![x]({link})\n\n" for link in links) + '<img src="images/logo.png">\n'})
        return [html_lib.unescape(src) for src in re.findall(r'src="([^"]*)"', shown["html"])], shown["warnings"]

    @unittest.skipUnless(PANDOC, "needs Pandoc")
    def test_a_picture_is_the_one_that_is_named_or_none(self):
        self.serve(self.pack(self.FILES))
        there, none = "/api/raw?path=images%2Flogo.png", "/api/raw?missing"
        found, said = self.pictures("index.md", "images/logo.png", "./images//logo.png", "../images/logo.png", "Images/logo.png", "cafe%CC%81.png", "/images/logo.png", "C:/away/far.png", "https://example.org/a.png")
        self.assertEqual(found, [there, there, none, none, "/api/raw?path=caf%C3%A9.png", none, none, "https://example.org/a.png", there])
        self.assertEqual(said, ["NOTE  live view: Not in report.mdz: Images/logo.png (images/logo.png is)"])
        self.assertEqual(self.pictures("chapters/one.md", "images/logo.png", "../images/logo.png"), ([none, there, none], []))
        from pdfmd_serve.core import ApiError
        with self.assertRaises(ApiError):
            self.core.raw({"missing": ""})

    @unittest.skipUnless(PANDOC, "needs Pandoc")
    def test_the_parts_of_pdfmds_own_report_name_files_from_its_folder(self):
        for ours in (True, False):
            with self.subTest(ours=ours):
                self.serve(self.pack({"manifest.json": {"spec": {"version": "1.2.2"}, "entryPoint": "report.md", **({"pdfmd": {"layout": 1, "main": "report.md"}} if ours else {})},
                                      "report.md": "---\ntitle: R\npdfmd-options:\n  parts: auto\n---\n", "parts/01-a.md": "# A\n", "parts/02-b.md": "# B\n", "images/logo.png": b"p"}))
                self.assertEqual(self.pictures("parts/01-a.md", "../images/logo.png")[0], ["/api/raw?path=images%2Flogo.png", "/api/raw?path=images%2Flogo.png" if ours else "/api/raw?missing"])
                self.assertEqual(self.leads("parts/01-a.md", "images/logo.png"), "images/logo.png" if ours else "Not in report.mdz: images/logo.png")
                self.assertIn("leads out of", self.leads("parts/01-a.md", "../../images/logo.png"))
                self.space.close()


class OutsideLinks(Served):
    """Links that lead out of an opened `.mdz`: "Open Anyway" (docs/design/mdz.md, MDZip §9.4–§9.6)."""

    def _query(self, cur: str, to: str) -> dict:
        from urllib.parse import urlencode

        return self.ask("GET", "/api/link?" + urlencode({"from": cur, "to": to}))

    def _open(self, cur: str, to: str, target: str, status: int = 200) -> dict:
        return self.ask("POST", "/api/link", {"from": cur, "to": to, "target": target}, status)

    def _setup_tree(self):
        nested = self.root / "outer" / "middle" / "leaf"
        nested.mkdir(parents=True)
        (nested / "Notes.md").write_text("# Top\n\n## Heading\n\nBeside the archive.\n", encoding="utf-8")
        (nested / "My Notes.md").write_text("# Spaces\n\nWith spaces.\n", encoding="utf-8")
        (nested / "Заметки 1.txt").write_text("Кириллица и текст\n", encoding="utf-8")
        (nested / "photo.png").write_bytes(b"\x89PNG\r\n\x1a\nfake")
        (nested / "paper.pdf").write_bytes(b"%PDF-1.4\nfake")
        (nested / "run.sh").write_text("#!/bin/sh\necho hi\n", encoding="utf-8")
        (nested / "page.html").write_text("<html><body>hi</body></html>\n", encoding="utf-8")
        (nested / "sub").mkdir()
        (nested / "sub" / "plain.txt").write_text("in subfolder\n", encoding="utf-8")
        (self.root / "outer" / "two_up.md").write_text("# Two Up\n", encoding="utf-8")
        other = nested / "other.mdz"
        with zipfile.ZipFile(other, "w", zipfile.ZIP_DEFLATED) as zf:
            zf.writestr("index.md", "# Other\n")
        archive = nested / "report.mdz"
        with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as zf:
            zf.writestr("index.md", "# Index\n\n[notes](../Notes.md)\n")
            zf.writestr("chapters/one.md", "# One\n")
        return nested, archive

    def test_beside_two_up_subfolder_spaces_cyrillic_and_heading_while_protected(self):
        nested, archive = self._setup_tree()
        self.serve(archive)
        self.assertTrue(self.space.protected)
        # Decoy beside the unpacked working folder must NEVER be read
        (self.space.folder.parent / "Notes.md").write_text("DECOY IN WORKING FOLDER\n", encoding="utf-8")

        cases = [
            ("index.md", "../Notes.md#heading", nested / "Notes.md", "markdown", "heading", "Beside the archive."),
            ("index.md", "../../../two_up.md", self.root / "outer" / "two_up.md", "markdown", "", "# Two Up"),
            ("chapters/one.md", "../../sub/plain.txt", nested / "sub" / "plain.txt", "text", "", "in subfolder"),
            ("index.md", "../My%20Notes.md", nested / "My Notes.md", "markdown", "", "With spaces."),
            ("index.md", "../%D0%97%D0%B0%D0%BC%D0%B5%D1%82%D0%BA%D0%B8%201.txt", nested / "Заметки 1.txt", "text", "", "Кириллица"),
            ("index.md", "../Заметки%201.txt", nested / "Заметки 1.txt", "text", "", "Кириллица"),
        ]
        for cur, link, expected_path, kind, place, snippet in cases:
            with self.subTest(cur=cur, link=link):
                asked = self._query(cur, link)
                self.assertIsNone(asked["path"])
                self.assertIn("leads out of report.mdz", asked["why"])
                self.assertEqual(asked["target"], str(expected_path.resolve()))
                opened = self._open(cur, link, asked["target"])
                self.assertEqual((opened["kind"], opened["place"], opened["readOnly"]), (kind, place, True))
                self.assertIn(snippet, opened["text"])
                # Second ask during the same opening marks it allowed
                again = self._query(cur, link)
                self.assertTrue(again["allowed"])

        # Nothing was written into the working folder or the archive; still protected & clean
        self.assertTrue(self.space.protected)
        self.assertEqual(self.ask("GET", "/api/mdz")["changed"], "")
        self.assertNotIn("Notes.md", [entry["name"] for entry in self.ask("GET", "/api/project")["tree"]])

        # Closing and reopening forgets the allowance (nothing stored on disk)
        self.ask("DELETE", "/api/mdz", {})
        self.serve(archive)
        self.assertFalse(self._query("index.md", "../Notes.md")["allowed"])

    def test_pictures_and_pdfs_open_read_only_and_embeds_stay_blocked_after_yes(self):
        nested, archive = self._setup_tree()
        self.serve(archive)

        for link, kind, mime, expected_bytes in (
            ("../photo.png", "image", "image/png", b"\x89PNG\r\n\x1a\nfake"),
            ("../paper.pdf", "pdf", "application/pdf", b"%PDF-1.4\nfake"),
        ):
            with self.subTest(link=link):
                asked = self._query("index.md", link)
                self.assertEqual(asked["target"], str((nested / link[3:]).resolve()))
                opened = self._open("index.md", link, asked["target"])
                self.assertEqual((opened["kind"], opened["readOnly"]), (kind, True))
                self.assertTrue(opened["id"])
                status, part = self.core.handle("GET", f"/api/link?id={opened['id']}")
                self.assertEqual((status, part.mime), (200, mime))
                with part.file:
                    self.assertEqual(part.file.read(), expected_bytes)

        # Even after saying Open Anyway to ../photo.png, an embedded image in the live view STILL does not load
        if PANDOC:
            shown = self.ask("POST", "/api/render", {"path": "index.md", "text": "![outside](../photo.png)\n"})
            self.assertEqual([html_lib.unescape(s) for s in re.findall(r'src="([^"]*)"', shown["html"])], ["/api/raw?missing"])
            # And rendering the read-only outside Markdown file itself loads no local pictures either
            outside_html = self.ask("POST", "/api/render", {"path": "", "text": "# Heading\n\n![pic](photo.png)\n", "outside": True})
            self.assertEqual([html_lib.unescape(s) for s in re.findall(r'src="([^"]*)"', outside_html["html"])], ["/api/raw?missing"])
            self.assertIn('id="heading"', outside_html["html"])

    def test_missing_file_asks_identically_and_reports_missing_only_after_yes(self):
        nested, archive = self._setup_tree()
        self.serve(archive)

        existing = self._query("index.md", "../Notes.md")
        missing = self._query("index.md", "../DoesNotExist.md")
        self.assertEqual(set(existing.keys()), set(missing.keys()))
        self.assertIsNone(missing["path"])
        self.assertEqual(missing["target"], str((nested / "DoesNotExist.md").resolve()))
        self.assertFalse(missing["allowed"])
        self.assertIn("leads out of report.mdz", missing["why"])

        refused = self._open("index.md", "../DoesNotExist.md", missing["target"], 404)
        self.assertEqual(refused["code"], "no_file")
        self.assertIn("not there", refused["error"])
        # Missing file is not remembered as allowed
        self.assertFalse(self._query("index.md", "../DoesNotExist.md")["allowed"])

    def test_refused_without_question_folder_other_mdz_disallowed_types_and_moved_archive(self):
        nested, archive = self._setup_tree()
        self.serve(archive)

        for link, fragment in (
            ("../sub", "folder"),
            ("../sub/", "folder"),
            ("..", "folder"),
            ("../other.mdz", "another .mdz"),
            ("../other.mdz/index.md", "another .mdz"),
            ("../run.sh", "only Markdown, plain text, pictures and PDFs"),
            ("../page.html", "only Markdown, plain text, pictures and PDFs"),
            ("/etc/passwd", "Not in"),
        ):
            with self.subTest(link=link):
                asked = self._query("index.md", link)
                self.assertIsNone(asked["path"])
                self.assertNotIn("target", asked)
                self.assertIn(fragment, asked["why"])

        # Direct POST on disallowed types or folders or another .mdz is refused too
        self.assertEqual(self._open("index.md", "../run.sh", str((nested / "run.sh").resolve()), 415)["code"], "unsupported_type")
        self.assertEqual(self._open("index.md", "../page.html", str((nested / "page.html").resolve()), 415)["code"], "unsupported_type")
        self.assertEqual(self._open("index.md", "../sub", str((nested / "sub").resolve()), 400)["code"], "folder")
        self.assertEqual(self._open("index.md", "../other.mdz", str((nested / "other.mdz").resolve()), 403)["code"], "archive_link")

        # Once the .mdz is moved away, every outside link is refused without a question
        archive.rename(nested / "moved.mdz")
        moved = self._query("index.md", "../Notes.md")
        self.assertIsNone(moved["path"])
        self.assertNotIn("target", moved)
        self.assertIn("no longer where it was opened", moved["why"])
        self.assertEqual(self._open("index.md", "../Notes.md", str((nested / "Notes.md").resolve()), 404)["code"], "gone")

    @unittest.skipIf(os.name == "nt", "POSIX symlinks")
    def test_symlink_shows_resolved_target_and_rejects_swap_between_question_and_yes(self):
        nested, archive = self._setup_tree()
        real_a = self.root / "outer" / "real_a.md"
        real_b = self.root / "outer" / "real_b.md"
        real_a.write_text("# Real A\n", encoding="utf-8")
        real_b.write_text("# Real B\n", encoding="utf-8")
        sym = nested / "alias.md"
        sym.symlink_to(real_a)
        sym_sh = nested / "sneaky.md"
        sym_sh.symlink_to(nested / "run.sh")
        sym_dir = nested / "dirlink"
        sym_dir.symlink_to(nested / "sub")
        sym_mdz = nested / "mdzlink.md"
        sym_mdz.symlink_to(nested / "other.mdz")

        self.serve(archive)

        # Symlink question names the fully resolved target path
        asked = self._query("index.md", "../alias.md")
        self.assertEqual(asked["target"], str(real_a.resolve()))
        opened = self._open("index.md", "../alias.md", asked["target"])
        self.assertIn("# Real A", opened["text"])

        # Symlinks to disallowed type, folder, or another .mdz are refused without a question
        for bad in ("../sneaky.md", "../dirlink", "../mdzlink.md"):
            with self.subTest(bad=bad):
                self.assertNotIn("target", self._query("index.md", bad))

        # Swapping the symlink between question and yes is refused with 409 target_changed
        shown = self._query("index.md", "../alias.md")["target"]
        sym.unlink()
        sym.symlink_to(real_b)
        swapped = self._open("index.md", "../alias.md", shown, 409)
        self.assertEqual(swapped["code"], "target_changed")
        # Server never takes a bare path without matching from/to
        self.assertEqual(self.ask("POST", "/api/link", {"path": str(real_b.resolve())}, 400)["code"], "body")


class Endings(Served):
    """What closing must not do: write an archive that nobody asked for, or take away the last copy of something."""

    def setUp(self):
        super().setUp()
        self.archive = self.pack({"report.md": "# Hi\n"})

    def own(self):
        trust.record_saved(self.archive)
        return self.serve(self.archive)

    def test_an_archive_that_was_moved_is_not_written_at_its_old_place(self):
        self.own()
        built(self.space.folder)
        self.archive.rename(self.root / "moved.mdz")
        self.assertEqual(self.ask("DELETE", "/api/mdz", {}, 409)["code"], "gone")
        self.assertTrue(self.ask("DELETE", "/api/mdz", {"discard": True})["closed"])
        self.assertEqual([path.name for path in self.root.glob("*.mdz")], ["moved.mdz"])

    def test_a_server_that_ends_keeps_the_folder_of_an_archive_that_is_gone(self):
        self.own()
        self.archive.unlink()
        self.core.close()
        self.assertFalse(self.archive.exists())
        self.assertEqual([item.archive for item in workspace.left_over(self.place)], [self.archive])
        self.serve(self.archive)
        self.assertTrue(self.ask("GET", "/api/mdz")["recovered"])
        self.ask("POST", "/api/mdz", {})
        self.assertEqual(self.names(self.archive)["report.md"], b"# Hi\n")

    def test_what_another_program_wrote_into_a_protected_folder_is_not_thrown_away(self):
        self.serve(self.archive)
        (self.space.folder / "report.md").write_text("# From another program\n", encoding="utf-8")
        self.assertEqual(self.ask("GET", "/api/mdz")["changed"], "text")
        self.assertEqual(self.ask("DELETE", "/api/mdz", {}, 409)["code"], "changed")
        self.core.close()
        self.assertEqual(len(workspace.left_over(self.place)), 1)

    def test_a_protected_archive_that_is_gone_closes(self):
        self.serve(self.archive)
        self.archive.unlink()
        self.assertTrue(self.ask("DELETE", "/api/mdz", {})["closed"])


class Links(Served):
    def setUp(self):
        super().setUp()
        self.archive = self.root / "links.mdz"
        with zipfile.ZipFile(self.archive, "w") as zf:
            zf.writestr("report.md", "# Hi\n")
            info = zipfile.ZipInfo("short.md")
            info.create_system, info.external_attr = 3, 0o120777 << 16
            zf.writestr(info, "report.md")
        trust.record_saved(self.archive)
        self.serve(self.archive)

    def test_the_first_save_asks_what_to_do_with_links(self):
        self.write("# Mine\n")
        answer = self.ask("POST", "/api/mdz", {}, 409)
        self.assertEqual((answer["code"], answer["links"]), ("links", ["short.md"]))
        self.ask("POST", "/api/mdz", {"links": "sideways"}, 400)
        self.ask("POST", "/api/mdz", {"links": "keep"})
        self.assertIn("short.md", self.names(self.archive))
        self.write("# Again\n")
        self.ask("POST", "/api/mdz", {})                       # asked once for each opening

    def test_links_can_be_left_out(self):
        self.ask("POST", "/api/mdz", {"links": "remove"})
        self.assertNotIn("short.md", self.names(self.archive))


class NoArchive(Served):
    def test_an_ordinary_folder_has_none(self):
        folder = self.root / "plain"
        folder.mkdir()
        (folder / "a.md").write_text("# A\n", encoding="utf-8")
        self.core = serve_core(folder)
        self.assertNotIn("mdz", self.ask("GET", "/api/project"))
        for method in ("GET", "PUT", "POST", "DELETE"):
            self.assertEqual(self.ask(method, "/api/mdz", {}, 409)["code"], "no_archive")


class CommandLine(Served):
    def start(self, archive: Path) -> tuple[subprocess.Popen, dict]:
        process = subprocess.Popen([sys.executable, str(ROOT / "pdfmd.py"), "--serve", str(archive)], cwd=self.root, stdout=subprocess.PIPE,
                                   stderr=subprocess.PIPE, text=True, encoding="utf-8", env=self.env)

        def end():
            process.terminate()
            process.communicate(timeout=30)
        self.addCleanup(end)
        line = process.stdout.readline()
        self.assertTrue(line, "" if line else process.stderr.read())
        return process, json.loads(line)

    def http(self, info: dict, method: str, path: str, body: dict | None = None) -> tuple[int, dict]:
        connection = http.client.HTTPConnection("127.0.0.1", info["port"], timeout=30)
        self.addCleanup(connection.close)
        connection.request(method, path, json.dumps(body) if body is not None else None, {"Authorization": "Bearer " + info["token"]})
        answer = connection.getresponse()
        return answer.status, json.loads(answer.read())

    def test_the_server_opens_an_archive_and_tidies_up_when_it_ends(self):
        archive = self.pack({"report.md": "# Hi\n"})
        process, info = self.start(archive)
        self.assertEqual(info["archive"], str(archive))
        self.assertTrue(self.http(info, "GET", "/api/project")[1]["mdz"]["protected"])
        self.assertEqual(self.http(info, "POST", "/api/build", {"file": "report.md"})[0], 403)
        self.assertEqual(len(list(self.place.iterdir())), 1)
        process.terminate()
        process.wait(timeout=30)
        self.assertEqual(list(self.place.iterdir()) if os.name == "posix" else [], [])

    def test_a_second_server_is_refused_and_unsaved_text_waits(self):
        archive = self.pack({"report.md": "# Hi\n"})
        process, info = self.start(archive)
        self.http(info, "PUT", "/api/mdz", {"editing": True})
        had = self.http(info, "GET", "/api/file?path=report.md")[1]["hash"]
        self.http(info, "PUT", "/api/file", {"path": "report.md", "text": "# Mine\n", "hash": had})
        second = subprocess.run([sys.executable, str(ROOT / "pdfmd.py"), "--serve", str(archive)], cwd=self.root, capture_output=True, text=True,
                                encoding="utf-8", env=self.env, timeout=60)
        self.assertEqual((second.returncode, second.stdout), (2, ""))
        self.assertIn("is open already", second.stderr)
        while_open = subprocess.run([sys.executable, str(ROOT / "pdfmd.py"), "--api", "GET", "/api/mdz/left"], cwd=self.root, capture_output=True, text=True,
                                    encoding="utf-8", env=self.env, timeout=60)
        self.assertEqual((json.loads(while_open.stdout)["left"], json.loads(while_open.stdout)["open"]), ([], [str(archive)]))
        process.kill()
        process.wait(timeout=30)
        listed = subprocess.run([sys.executable, str(ROOT / "pdfmd.py"), "--api", "GET", "/api/mdz/left"], cwd=self.root, capture_output=True, text=True,
                                encoding="utf-8", env=self.env, timeout=60)
        self.assertEqual([item["archive"] for item in json.loads(listed.stdout)["left"]], [str(archive)], listed.stderr)
        _, again = self.start(archive)
        self.assertTrue(self.http(again, "GET", "/api/mdz")[1]["recovered"])

    def test_a_file_that_is_no_archive_is_refused_in_words(self):
        (self.root / "bad.mdz").write_bytes(b"no zip")
        for name in ("bad.mdz", "none.mdz"):
            done = subprocess.run([sys.executable, str(ROOT / "pdfmd.py"), "--serve", name], cwd=self.root, capture_output=True, text=True, encoding="utf-8",
                                  env=self.env, timeout=60)
            self.assertNotEqual(done.returncode, 0)
            self.assertIn(name, done.stderr)
            self.assertNotIn("Traceback", done.stderr)


if __name__ == "__main__":
    unittest.main()
