"""`pdfmd --serve` and `pdfmd --api` (entry 3do): the JSON core, the HTTP shell, the command line, and that the shapes are the ones the page's
fixtures show (the page is built against the fixtures, so a drift here breaks the page)."""

from __future__ import annotations

import base64
import contextlib
from concurrent.futures import ThreadPoolExecutor
import http.client
import io
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock
from urllib.parse import urlencode

sys.path.insert(0, str(Path(__file__).resolve().parent))  # tests/, for isolation_support
import isolation_support  # noqa: E402,F401  (the run's own cache, config and data folders: never the real ones)
from env_support import can_symlink, hidden_tools  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "lib"))
sys.path.insert(0, str(ROOT / "tests"))

import pdfmd as _pdfmd  # noqa: E402,F401  (binds the shared excerpt commands)
from pdfmd_serve import API_VERSION, ApiError, Core, Server, unsaved  # noqa: E402

PANDOC = shutil.which("pandoc")
WEB = ROOT / "gui" / "web"


def _alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except OSError:
        return False
    return True


def _kill(pid: int) -> None:
    if os.name == "posix" and _alive(pid):
        import signal
        os.kill(pid, signal.SIGTERM)


def answer_status(connection) -> int:
    """The status of the answer, read to its end: closing a keep-alive connection with the answer unread resets it (Windows
    raises ConnectionResetError in the server's idle handler, which prints a traceback), so every test reads the body."""
    response = connection.getresponse()
    response.read()
    return response.status


def fixtures() -> dict:
    text = (WEB / "fixtures" / "fixtures.js").read_text(encoding="utf-8")
    return json.loads(text.split("window.FIXTURES = ", 1)[1].rstrip().rstrip(";"))


class Folder(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name).resolve() / "proj"
        self.root.mkdir()
        (self.root / "report.md").write_text("---\ntitle: T\n---\n\n# One\n\ntext\n\n```\n# not a heading\n```\n\n## Two ##\n", encoding="utf-8")
        (self.root / "refs.bib").write_text("@book{a, title={T}}\n", encoding="utf-8")
        (self.root / "sub").mkdir()
        (self.root / "sub" / "n.md").write_text("# N\n", encoding="utf-8")
        (self.root / ".hidden").write_text("x", encoding="utf-8")
        self.core = Core(self.root, pick_main=lambda root: (root / "report.md", "the only one"),
                         discover=lambda root, main: [{"role": "bibliography", "file": "refs.bib"}])

    def get(self, target):
        return self.core.handle("GET", target)


class Handlers(Folder):
    def test_a_chosen_file_is_linked_where_it_is_or_copied(self):
        def attach(core, **more):
            body = {"document": "report.md", "kind": "image", "name": "Pot 1.PNG", "data": base64.b64encode(b"one").decode(), "folder": "images", "pattern": "{document}-{number}", **more}
            status, answer = core.handle("POST", "/api/attach", body)
            return status, answer.get("code") or (answer["path"], answer["link"], answer["copied"])

        root, two = self.root, base64.b64encode(b"two").decode()
        (root / "figs").mkdir()
        (root / "figs" / "Pot 1.png").write_bytes(b"one")
        core = Core(root)
        self.assertEqual(attach(core), (200, ("figs/Pot 1.png", "figs/Pot 1.png", False)), "the project has it")
        self.assertFalse((root / "images").exists())
        self.assertEqual(attach(core, data=two, look=True), (200, ("images/report-1.png", "images/report-1.png", True)), "only what would be done")
        self.assertFalse((root / "images").exists())
        self.assertEqual(attach(core, data=two), (201, ("images/report-1.png", "images/report-1.png", True)), "the name alone is not enough")
        self.assertEqual((root / "images" / "report-1.png").read_bytes(), b"two")
        self.assertEqual(attach(core, name="x.jpg", data=two)[1][0], "images/report-2.jpg", "a number is one picture's, whatever its ending")
        self.assertEqual(attach(core, name="C:\\a\\new.svg", pattern="{name}")[1][0], "images/new.svg")
        self.assertEqual(attach(core, name="new.svg", data=two, pattern="{name}")[1][0], "images/new-2.svg", "never over a file")
        self.assertEqual(attach(core, name="d.csv", kind="table", data=two, folder="tables", pattern="{name}")[1][0], "tables/d.csv")
        (root / "sub").mkdir(exist_ok=True)
        (root / "sub" / "p.md").write_text("# P\n", encoding="utf-8")
        self.assertEqual(attach(core, document="sub/p.md"), (200, ("figs/Pot 1.png", "../figs/Pot 1.png", False)))
        part = Core(root, document_of=lambda path: root / "report.md" if path.parent.name == "sub" else None)
        self.assertEqual(attach(part, document="sub/p.md", data=two, name="q.png")[1], ("images/p-1.png", "images/p-1.png", True), "a part's pictures are read from its document's folder")
        self.assertEqual(attach(part, document="sub/p.md", path="figs/Pot 1.png", data=None, name=None), (200, ("figs/Pot 1.png", "figs/Pot 1.png", False)), "a window knows the place")
        self.assertEqual([core.handle("POST", "/api/attach", {"document": "sub/p.md", "kind": "image", "path": "figs/Pot 1.png"})[1]["home"] for core in (core, part)], ["sub", "."], "the folder that links are read from")
        for more, code in (({"path": "../x.png"}, "outside"), ({"path": "figs/none.png"}, "no_file"), ({"path": "report.md"}, "not_attachable"), ({"folder": "../../out"}, "outside"), ({"folder": ".git"}, "outside"), ({"name": "run.command"}, "not_attachable"), ({"data": "%%"}, "body"),
                           ({"kind": "program"}, "body"), ({"document": "ghost.md"}, "no_file"), ({"pattern": ""}, "body")):
            with self.subTest(more=more):
                self.assertEqual(attach(core, **{"data": two, **more})[1], code)
        self.assertEqual(attach(core, name="z.png", data=base64.b64encode(b"three").decode(), pattern="../../{name}")[1][0], "images/-..-z.png")

    def test_invalid_api_target_returns_a_structured_error(self):
        with mock.patch("pdfmd_serve.core.urlsplit", side_effect=ValueError("invalid target")):
            status, answer = self.core.handle("GET", "/api/project")
        self.assertEqual(status, 400)
        self.assertEqual((answer["code"], answer["api"]), ("request-target", API_VERSION))
        self.assertIn("request path", answer["error"])

    def test_real_request_targets_are_parsed_without_decoding_route_names(self):
        for target, status, code in (("http://[::1", 400, "request-target"),
                                     ("/api/%70roject", 404, "no_route")):
            with self.subTest(target=target):
                actual, answer = self.get(target)
                self.assertEqual((actual, answer["code"]), (status, code))

    def tied_session(self):
        from pdfmd_serve.commands import serve_core

        (self.root / "other.md").write_text("Other.\n", encoding="utf-8")
        (self.root / ".pdfmd").mkdir()
        (self.root / ".pdfmd" / "ranking.yaml").write_text("by: [priority]\n", encoding="utf-8")
        self.addCleanup(os.chdir, Path.cwd())
        return serve_core(self.root)

    @unittest.skipUnless(can_symlink(), "needs symbolic links")
    def test_main_ranking_never_opens_an_external_alias(self):
        session = self.tied_session()
        outside = self.root.parent / "outside.md"
        outside.write_text("# Outside\n", encoding="utf-8")
        (self.root / "alias.md").symlink_to(outside)
        accessed = []
        original = Path.open

        def track(path, *args, **kwargs):
            if path.resolve() == outside:
                accessed.append(path.name)
            return original(path, *args, **kwargs)

        with mock.patch.object(Path, "open", new=track):
            status, project = session.handle("GET", "/api/project")
            self.assertEqual(status, 200)
            self.assertEqual(project["mainCandidates"], ["other.md", "report.md"])
            self.assertEqual(session.handle("PUT", "/api/project", {"main": "alias.md"})[0], 400)
            self.assertEqual(session.handle("PUT", "/api/project", {"main": "other.md"})[0], 200)
        self.assertEqual(accessed, [])

    @unittest.skipUnless(can_symlink(), "needs symbolic links")
    def test_main_ranking_does_not_reopen_a_replaced_candidate(self):
        import pdfmd
        from pdfmd_serve.commands import serve_main_document

        self.tied_session()
        candidate = self.root / "other.md"
        outside = self.root.parent / "outside.md"
        outside.write_text("Outside fixture.\n", encoding="utf-8")
        original_layers = pdfmd.ranking_layers
        original_open = Path.open
        reopened = []

        def replace_candidate(*args, **kwargs):
            candidate.unlink()
            candidate.symlink_to(outside)
            return original_layers(*args, **kwargs)

        def track(path, *args, **kwargs):
            if path == candidate and path.is_symlink():
                reopened.append(path.name)
                return io.StringIO("Replacement fixture.\n")
            return original_open(path, *args, **kwargs)

        with mock.patch.object(pdfmd, "ranking_layers", side_effect=replace_candidate), \
                mock.patch.object(Path, "open", new=track):
            serve_main_document(self.root)
        self.assertEqual(reopened, [])

    def test_a_file_that_pdfmd_wrote_is_not_proposed_and_no_candidate_is_opened_twice(self):
        from pdfmd_buildinfo.record import output_fingerprint, output_key
        from pdfmd_serve.commands import serve_main_document

        session = self.tied_session()
        records = self.root / ".cache" / "pdfmd" / "builds" / "one"
        records.mkdir(parents=True)
        copy, source = self.root / "other.md", self.root / "report.md"
        (records / "20261225-100000-ok.log").write_text(
            f"pdfmd build record\nwritten:   {output_key(copy)} {output_fingerprint(copy)}\nsource:    {output_key(source)}\n",
            encoding="utf-8")
        opened = []
        original = Path.open

        def track(path, *args, **kwargs):
            opened.append(path.name)
            return original(path, *args, **kwargs)

        with mock.patch.object(Path, "open", new=track):
            main, _, tied = serve_main_document(self.root)
        self.assertEqual((main, tied), (source.resolve(), []))
        self.assertNotIn("report.md", opened, "ranked by the text that was read under the folder's checks")
        copy.write_text("Mine now.\n", encoding="utf-8")
        self.assertEqual(session.handle("GET", "/api/project")[1]["mainCandidates"], ["other.md", "report.md"])

    @unittest.skipUnless(can_symlink(), "needs symbolic links")
    def test_main_ranking_excludes_the_direct_routes_private_folders(self):
        session = self.tied_session()
        for directory in (".git", "node_modules"):
            with self.subTest(directory=directory):
                private = self.root / directory / "private.md"
                private.parent.mkdir()
                private.write_text("Private.\n", encoding="utf-8")
                (self.root / (directory.lstrip(".") + ".md")).symlink_to(private)
                name = private.relative_to(self.root).as_posix()
                self.assertEqual(session.handle("PUT", "/api/project", {"main": name})[0], 400)
                self.assertEqual(session.handle("GET", f"/api/file?path={name}")[0], 403)
        self.assertEqual(session.handle("GET", "/api/project")[1]["mainCandidates"], ["other.md", "report.md"])

    def test_the_main_document_stays_when_another_file_is_saved(self):
        from pdfmd_serve.commands import serve_core

        def ask(session, target="/api/project", method="GET", body=None):
            status, answer = session.handle(method, target, body)
            self.assertEqual(status, 200, answer)
            return answer["main"], answer["mainPinned"], answer["mainByRule"]

        folder = self.root / "two"
        folder.mkdir()
        self.addCleanup(os.chdir, Path.cwd())
        for name, age in (("a.md", 100), ("b.md", 200)):
            (folder / name).write_text("# " + name + "\n", encoding="utf-8")
            os.utime(folder / name, (1_700_000_000 - age,) * 2)
        session = serve_core(folder)
        self.assertEqual(ask(session), ("a.md", False, "a.md"))
        os.utime(folder / "b.md", (1_700_000_100,) * 2)
        self.assertEqual(ask(session), ("a.md", False, "b.md"), "b.md was saved: pdfmd alone would take it now")
        self.assertEqual(session.handle("POST", "/api/file", {"path": "new.md", "text": ""})[0], 201)
        self.assertEqual(ask(session), ("a.md", False, "new.md"), "a new empty file")
        (folder / "new.md").unlink()
        self.assertEqual(ask(serve_core(folder)), ("b.md", False, "b.md"), "a folder that is opened anew")
        self.assertEqual(ask(session, "/api/project?main=newest"), ("b.md", False, "b.md"), "the setting that asks the rule each time")

        self.assertEqual(ask(session, method="PUT", body={"main": "a.md"}), ("a.md", True, "b.md"))
        self.assertEqual(ask(session, "/api/project?main=newest"), ("a.md", True, "b.md"), "a pin is above the setting")
        self.assertEqual(ask(serve_core(folder)), ("a.md", True, "b.md"), "and is known to the next server")
        (folder / "a.md").rename(folder / "c.txt")
        lost = session.handle("GET", "/api/project")[1]
        self.assertEqual((lost["main"], lost["mainPinned"], lost["mainPinLost"]), ("b.md", False, "a.md"))
        (folder / "c.txt").rename(folder / "a.md")
        self.assertEqual(ask(session), ("a.md", True, "b.md"), "a file that comes back is the main document again")
        self.assertEqual(ask(session, method="PUT", body={"main": None}), ("b.md", False, "b.md"))
        (folder / "a.md").unlink()
        (folder / "b.md").unlink()
        self.assertEqual(ask(session), (None, False, None))

    def test_marks_are_added_after_a_pdf_and_never_change_it(self):
        def pdf(method, body):
            return self.core.handle(method, "/api/pdf", body)

        def sent(tail):
            return base64.b64encode(tail).decode("ascii")

        old, tail = b"%PDF-1.7\n1 0 obj\nendobj\n%%EOF\n", b"\n2 0 obj\nendobj\nstartxref\n9\n%%EOF"
        file = self.root / "paper.pdf"
        file.write_bytes(old)
        status, first = self.core.handle("GET", "/api/pdf?path=paper.pdf")
        self.assertEqual((status, first["size"], first["madeFrom"]), (200, len(old), None))
        status, marked = pdf("PUT", {"path": "paper.pdf", "hash": first["hash"], "keep": len(old), "tail": sent(tail)})
        self.assertEqual((status, file.read_bytes()), (200, old + tail))
        again = tail.replace(b"9", b"8")
        status, second = pdf("PUT", {"path": "paper.pdf", "hash": marked["hash"], "keep": len(old), "tail": sent(again)})
        self.assertEqual((status, file.read_bytes()), (200, old + again), "a second save takes the place of the first one's end")
        for body, code in (({"hash": marked["hash"]}, "conflict"), ({"hash": None}, "conflict"), ({"keep": len(old) - 3}, "keep"),
                           ({"keep": 10 ** 6}, "keep"), ({"keep": 0}, "body"), ({"keep": True}, "body"), ({"keep": "9"}, "body"), ({"tail": "%%"}, "body"),
                           ({"tail": None}, "body"), ({"tail": sent(b"rubbish")}, "tail"), ({"path": "../paper.pdf"}, "outside"),
                           ({"path": "none.pdf"}, "no_file"), ({"path": "doc.md"}, "not_pdf")):
            with self.subTest(body=body):
                asked = {"path": "paper.pdf", "hash": second["hash"], "keep": len(old), "tail": sent(tail), **body}
                self.assertEqual(pdf("PUT", asked)[1]["code"], code)
                self.assertEqual(file.read_bytes(), old + again)
        with self.subTest("a PDF with something after its last %%EOF, as some programs leave it"):
            odd = self.root / "odd.pdf"
            odd.write_bytes(old + b"<!-- made by a server -->\n")
            size = odd.stat().st_size
            for part in (tail, again):
                known = self.core.handle("GET", "/api/pdf?path=odd.pdf")[1]["hash"]
                self.assertEqual(pdf("PUT", {"path": "odd.pdf", "hash": known, "keep": size, "tail": sent(part)})[0], 200)
                self.assertEqual(odd.read_bytes(), old + b"<!-- made by a server -->\n" + part)
        status, clean = pdf("PUT", {"path": "paper.pdf", "hash": second["hash"], "keep": len(old), "tail": ""})
        self.assertEqual((status, file.read_bytes(), clean["hash"]), (200, old, first["hash"]), "every mark taken back")

    def test_a_built_pdf_is_marked_in_a_copy(self):
        for name in ("paper.md", "paper-marked-2.md"):
            (self.root / name).write_text("# P\n", encoding="utf-8")
        (self.root / "paper.pdf").write_bytes(b"%PDF-1.7\n%%EOF")
        self.assertEqual(self.core.handle("GET", "/api/pdf?path=paper.pdf")[1]["madeFrom"], "paper.md")
        made = [self.core.handle("POST", "/api/pdf", {"path": "paper.pdf"}) for _ in range(2)]
        self.assertEqual([(status, answer["path"], answer["madeFrom"]) for status, answer in made],
                         [(201, "paper-marked.pdf", None), (201, "paper-marked-3.pdf", None)], "a name that a build would replace is passed over")
        self.assertEqual((self.root / "paper-marked.pdf").read_bytes(), b"%PDF-1.7\n%%EOF")

    def test_an_explanation_is_read_once_by_a_person_and_not_once_in_a_folder(self):
        from pdfmd_serve.commands import serve_core

        self.addCleanup(os.chdir, Path.cwd())
        file = self.root.parent / "data" / "hints.json"
        first = serve_core(self.root)
        self.assertTrue(str(first.hints).endswith(os.path.join("studio", "hints.json")))
        first.hints = file
        self.assertEqual(first.handle("GET", "/api/hints")[1]["seen"], [])
        for name in ("main-stays", "part-only", "main-stays"):
            status, answer = first.handle("PUT", "/api/hints", {"seen": name})
        self.assertEqual((status, answer["seen"]), (200, ["main-stays", "part-only"]))
        other = serve_core(self.root / "sub")
        other.hints = file
        self.assertEqual(other.handle("GET", "/api/hints")[1]["seen"], ["main-stays", "part-only"])
        for body in ({}, {"seen": ""}, {"seen": 5}, {"seen": "../x"}, {"seen": "a" * 65}):
            with self.subTest(body=body):
                self.assertEqual(other.handle("PUT", "/api/hints", body)[1]["code"], "seen")
        self.assertEqual(other.handle("PUT", "/api/hints", {"seen": None})[1]["seen"], [])
        for broken in ("", "{}", "[5"):
            file.write_text(broken, encoding="utf-8")
            self.assertEqual(first.handle("GET", "/api/hints")[1]["seen"], [], broken)
        self.assertEqual(self.core.handle("PUT", "/api/hints", {"seen": "main-stays"})[1]["seen"], ["main-stays"], "without a file: until the server ends")
        self.assertEqual(self.get("/api/hints")[1]["seen"], ["main-stays"])

    def test_the_pdf_beside_a_document(self):
        from pdfmd_serve.commands import serve_core

        self.addCleanup(os.chdir, Path.cwd())
        (self.root / "report.md").write_text("---\npdfmd-options:\n  parts: parts\n---\n\n# One\n", encoding="utf-8")
        (self.root / "parts").mkdir()
        (self.root / "parts" / "10-a.md").write_text("# A\n", encoding="utf-8")
        core = serve_core(self.root)

        def built(name):
            answer = core.handle("GET", "/api/built?path=" + name)[1]
            return answer["pdf"], answer["older"]

        def aged(name, seconds):
            os.utime(self.root / name, (1_700_000_000 + seconds,) * 2)

        self.assertEqual(built("report.md"), (None, False))
        for name in ("report.pdf", "refs.pdf", "report.a.pdf", "parts/10-a.pdf"):
            (self.root / name).write_bytes(b"%PDF-1.4\n%%EOF")
            aged(name, 10)
        aged("report.md", 0)
        aged("parts/10-a.md", 5)
        self.assertEqual((built("report.md"), built("parts/10-a.md")), (("report.pdf", False), ("report.a.pdf", False)), "a part's PDF has the document's name and stands beside it")
        self.assertEqual(built("refs.bib"), (None, False), "a bibliography is no document")
        aged("parts/10-a.md", 20)
        self.assertEqual((built("report.md"), built("parts/10-a.md")), (("report.pdf", True), ("report.a.pdf", True)), "a part that was saved later")
        self.assertEqual(built("gone.md"), (None, False))
        self.assertEqual(core.handle("GET", "/api/built?path=../x.md")[0], 403)
        (self.root / "report.pdf").unlink()
        (self.root / "report.pdf").mkdir()
        self.assertEqual(built("report.md"), (None, False), "a folder of that name")

    def test_the_open_files_come_back_for_each_folder(self):
        from pdfmd_serve.commands import serve_core

        self.addCleanup(os.chdir, Path.cwd())
        first = serve_core(self.root)
        self.assertTrue(str(first.tabs).endswith(os.path.join("studio", "tabs")))
        data = self.root.parent / "data"
        first.tabs = data
        self.assertEqual(first.handle("GET", "/api/tabs"), (200, {"open": [], "front": None, "api": API_VERSION}))
        self.assertEqual(first.handle("PUT", "/api/tabs", {"open": ["sub/n.md", "report.md"], "front": "report.md"})[0], 200)
        again = Core(self.root, tabs=data)
        self.assertEqual(again.handle("GET", "/api/tabs")[1]["open"], ["sub/n.md", "report.md"])
        self.assertEqual(again.handle("GET", "/api/tabs")[1]["front"], "report.md")
        self.assertEqual(Core(self.root / "sub", tabs=data).handle("GET", "/api/tabs")[1]["open"], [], "another folder has its own")
        again.handle("PUT", "/api/tabs", {"open": ["ghost.md", "report.md", "../out.md", "report.md"], "front": "ghost.md"})
        self.assertEqual({k: v for k, v in again.handle("GET", "/api/tabs")[1].items() if k != "api"}, {"open": ["report.md"], "front": None}, "what is gone or outside is left out")
        for body in ({}, {"open": "report.md"}, {"open": [5]}, {"open": [""]}, {"open": ["report.md"], "front": "other.md"}):
            with self.subTest(body=body):
                self.assertEqual(again.handle("PUT", "/api/tabs", body)[1]["code"], "tabs")
        kept = next(data.iterdir())
        for broken in ("", "[]", "[5", '{"folder": 1}', '{"open": 3}'):
            kept.write_text(broken, encoding="utf-8")
            self.assertEqual(again.handle("GET", "/api/tabs")[1]["open"], [], broken)
        self.core.handle("PUT", "/api/tabs", {"open": ["report.md"], "front": None})
        self.assertEqual(self.get("/api/tabs")[1]["open"], ["report.md"], "without a file: until the server ends")

    def test_what_can_be_pinned(self):
        self.core.pins = self.root.parent / "pins"
        self.assertEqual(self.core.handle("PUT", "/api/project", {"main": "sub/n.md"})[1]["main"], "sub/n.md")
        self.assertEqual(self.core.handle("PUT", "/api/project", {"main": "sub/../report.md"})[1]["main"], "report.md")
        for body in ({}, {"main": ""}, {"main": 5}, {"main": "refs.bib"}, {"main": "sub"}, {"main": "gone.md"}, {"main": "../x.md"}, {"main": "a\0.md"}):
            with self.subTest(body=body):
                status, answer = self.core.handle("PUT", "/api/project", body)
                self.assertEqual((status, answer["code"]), (400, "main"))
        for name, text, fits in (("main.tex", "% a paper\n\\documentclass{article}\n", True), ("old.tex", "\\documentstyle{article}", True), ("note.typ", "= T\n", True), ("split.tex", "\\input{class}\n\\begin {document}\n", True),
                                 ("intro.tex", "% \\documentclass{x}\nText\n", False), ("empty.tex", "", False)):
            with self.subTest(name=name):
                (self.root / name).write_text(text, encoding="utf-8")
                (self.root / name).with_suffix(".pdf").write_bytes(b"%PDF-1.4\n%%EOF")
                answer = self.core.handle("PUT", "/api/project", {"main": name})[1]
                self.assertEqual(answer.get("main") == name and answer["mainPinned"], fits)
                self.assertEqual(self.get("/api/pdf?path=" + name.rsplit(".", 1)[0] + ".pdf")[1]["madeFrom"], name if fits else None)
        self.core.handle("PUT", "/api/project", {"main": "report.md"})
        file = next((self.root.parent / "pins").iterdir())
        for broken in ("", "[]", '{"main": 5}', '{"folder": "/elsewhere", "main": "sub/n.md"}'):
            file.write_text(broken, encoding="utf-8")
            self.assertEqual(self.get("/api/project")[1]["mainPinned"], False, broken)

    def test_non_utf8_file_is_skipped_before_ranking(self):
        session = self.tied_session()
        (self.root / "binary.md").write_bytes(b"Text.\n\xff")
        status, project = session.handle("GET", "/api/project")
        self.assertEqual(status, 200)
        self.assertEqual(project["mainCandidates"], ["other.md", "report.md"])
        self.assertEqual(session.handle("PUT", "/api/project", {"main": "binary.md"})[0], 400)

    def test_empty_folders_and_a_tie_that_is_settled_once(self):
        from pdfmd_serve.commands import serve_core

        folder = self.root / "empty"
        folder.mkdir()
        here = Path.cwd()
        self.addCleanup(os.chdir, here)
        session = serve_core(folder)
        status, answer = session.handle("GET", "/api/project")
        self.assertEqual((status, answer["main"], answer["tree"]), (200, None, []))
        self.assertEqual(answer["mainCandidates"], [])
        for name, text in (("alpha.md", "# Alpha\n"), ("beta.md", "# Beta\n"), ("excluded.md", "---\npriority: never\n---\n")):
            status, _ = session.handle("POST", "/api/file", {"path": name, "text": text})
            self.assertEqual(status, 201)
        (folder / ".pdfmd").mkdir()
        (folder / ".pdfmd" / "ranking.yaml").write_text("by: [priority]\n", encoding="utf-8")
        _, project = session.handle("GET", "/api/project")
        self.assertIsNone(project["main"])
        self.assertEqual(project["mainCandidates"], ["alpha.md", "beta.md"])
        self.assertEqual(session.handle("PUT", "/api/project", {"main": "beta.md"})[0], 200)
        self.assertEqual(session.handle("GET", "/api/project")[1]["main"], "beta.md")
        again = serve_core(folder).handle("GET", "/api/project")[1]
        self.assertEqual((again["main"], again["mainPinned"]), ("beta.md", True), "the next server knows it too")
        self.assertEqual(sorted(path.name for path in folder.iterdir()), [".pdfmd", "alpha.md", "beta.md", "excluded.md"], "nothing is written into the folder")
        self.assertIsNone(session.handle("PUT", "/api/project", {"main": None})[1]["main"])
        self.assertIsNone(serve_core(folder).handle("GET", "/api/project")[1]["main"])
        bare = subprocess.run([sys.executable, str(ROOT / "scripts" / "pdfmd"), "--which"], cwd=folder,
                              env={**os.environ}, capture_output=True, text=True, encoding="utf-8")
        self.assertIn("tie for first place", bare.stdout + bare.stderr)
        (folder / "beta.md").unlink()
        self.assertEqual(session.handle("GET", "/api/project")[1]["main"], "alpha.md")

    def test_filesystem_failures_are_structured_api_errors(self):
        with mock.patch.object(Path, "read_bytes", side_effect=PermissionError("denied")):
            status, answer = self.get("/api/file?path=report.md")
            self.assertEqual((status, answer["api"], answer["code"]), (403, API_VERSION, "permission"))
        (self.root / "pic.png").touch()
        with mock.patch.object(Path, "open", side_effect=PermissionError("denied")):
            with self.assertRaises(ApiError) as error:
                self.core.raw({"path": "pic.png"})
            self.assertEqual((error.exception.status, error.exception.code), (403, "permission"))
        with mock.patch.object(self.core, "write_bytes", side_effect=OSError("disk error")):
            status, answer = self.core.handle("POST", "/api/file", {"path": "new.md", "text": "text"})
            self.assertEqual((status, answer["api"], answer["code"]), (500, API_VERSION, "filesystem"))

    def test_project_has_the_shape_of_the_fixture(self):
        status, project = self.get("/api/project")
        self.assertEqual(status, 200)
        self.assertEqual(project["api"], API_VERSION)
        fixture = fixtures()["project"]
        self.assertEqual(set(project) - {"api"}, set(fixture))
        self.assertEqual({type(v) for v in project.values()} - {type(None)}, {type(v) for v in fixture.values()} | {int})
        self.assertEqual(set(project["tree"][0]), set(fixture["tree"][0]))
        self.assertEqual(set(project["discovered"][0]), set(fixture["discovered"][0]))
        self.assertEqual(project["main"], "report.md")
        self.assertEqual([item["name"] for item in project["tree"]], ["refs.bib", "report.md", "sub/n.md"], "hidden files are not listed")

    def test_the_document_that_a_part_belongs_to(self):
        from pdfmd_serve.commands import serve_core

        for name, folder in (("report", "parts"), ("thesis", "chapters")):       # two documents in parts: each part has its own
            (self.root / folder / "20-methods").mkdir(parents=True)
            (self.root / f"{name}.md").write_text(f"---\npdfmd-options:\n  parts: {folder}\n---\n\nLead.\n", encoding="utf-8")
            for part in ("10-intro.md", "20-methods/10-sampling.md", "_draft.md"):
                (self.root / folder / part).write_text("# A\n", encoding="utf-8")
        (self.root / "broken.md").write_text("---\npdfmd-options:\n  parts: nowhere\n---\n\nB.\n", encoding="utf-8")
        self.addCleanup(os.chdir, Path.cwd())
        self.core = serve_core(self.root)
        said = io.StringIO()
        with contextlib.redirect_stderr(said):
            for name, document in (("parts/10-intro.md", "report.md"), ("parts/20-methods/10-sampling.md", "report.md"),
                                   ("parts/_draft.md", "report.md"), ("chapters/10-intro.md", "thesis.md"),
                                   ("report.md", None), ("thesis.md", None), ("sub/n.md", None), ("broken.md", None), ("refs.bib", None)):
                with self.subTest(name=name):
                    status, answer = self.get("/api/document?path=" + name)
                    self.assertEqual((status, answer["path"], answer["document"]), (200, name, document))
        self.assertEqual(said.getvalue(), "")
        self.assertEqual(self.get("/api/document?path=ghost.md")[1]["code"], "no_file")
        self.assertEqual(self.get("/api/document?path=../x.md")[0], 403)
        # the folder of the parts opened as the project: its document lies outside
        self.assertIsNone(serve_core(self.root / "parts").handle("GET", "/api/document?path=10-intro.md")[1]["document"])
        self.assertIsNone(Core(self.root).handle("GET", "/api/document?path=parts/10-intro.md")[1]["document"], "a core that was not told how")

    def test_outline_has_the_shape_of_the_fixture_and_skips_fences_and_front_matter(self):
        status, answer = self.get("/api/outline?path=report.md")
        self.assertEqual(status, 200)
        self.assertEqual(answer["items"], [{"level": 1, "title": "One", "line": 5}, {"level": 2, "title": "Two", "line": 13}])
        self.assertEqual(set(answer["items"][0]), set(fixtures()["outline"]["report.md"][0]))
        self.assertEqual(self.get("/api/outline?path=refs.bib")[1]["items"], [])

    def test_a_file_is_read_and_saved_with_its_mtime(self):
        # Start on an earlier tick even on a coarse Windows clock.
        os.utime(self.root / "report.md", (1_600_000_000, 1_600_000_000))
        _, read = self.get("/api/file?path=report.md")
        self.assertIn("# One", read["text"])
        status, saved = self.core.handle("PUT", "/api/file", {"path": "report.md", "text": "# Changed\n", "mtime": read["mtime"]})
        self.assertEqual(status, 200)
        self.assertEqual((self.root / "report.md").read_text(encoding="utf-8"), "# Changed\n")
        self.assertNotEqual(saved["mtime"], read["mtime"])
        # the old mtime now names a file that has changed: nothing is written
        status, refused = self.core.handle("PUT", "/api/file", {"path": "report.md", "text": "lost", "mtime": read["mtime"]})
        self.assertEqual((status, refused["code"]), (409, "conflict"))
        self.assertEqual(refused["mtime"], saved["mtime"])
        self.assertEqual((self.root / "report.md").read_text(encoding="utf-8"), "# Changed\n")
        # no mtime at all is the same as a stale one
        self.assertEqual(self.core.handle("PUT", "/api/file", {"path": "report.md", "text": "x"})[0], 409)

    def test_the_content_decides_whether_a_save_may_write(self):
        target, put = self.root / "report.md", lambda **body: self.core.handle("PUT", "/api/file", {"path": "report.md", **body})
        _, read = self.get("/api/file?path=report.md")
        self.assertEqual(read["hash"], hashlib.sha256(target.read_bytes()).hexdigest())
        # another program wrote a different text and left the same time (a coarse clock, or a tool that puts the time back)
        stamp = target.stat().st_mtime_ns
        target.write_text("# By another program\n", encoding="utf-8")
        os.utime(target, ns=(stamp, stamp))
        status, refused = put(text="mine\n", mtime=read["mtime"], hash=read["hash"])
        self.assertEqual((status, refused["code"]), (409, "conflict"))
        self.assertEqual(refused["hash"], hashlib.sha256(target.read_bytes()).hexdigest())
        self.assertEqual(target.read_text(encoding="utf-8"), "# By another program\n")
        # the same text with a newer time (a touch, a sync tool) is no conflict
        os.utime(target, ns=(stamp + 5_000_000_000, stamp + 5_000_000_000))
        status, saved = put(text="mine\n", mtime=read["mtime"], hash=refused["hash"])
        self.assertEqual(status, 200, saved)
        self.assertEqual(target.read_text(encoding="utf-8"), "mine\n")
        # the answer of a save names the version for the next one
        self.assertEqual(saved["hash"], hashlib.sha256(target.read_bytes()).hexdigest())
        self.assertEqual(put(text="again\n", hash=saved["hash"])[0], 200)
        self.assertEqual(put(text="lost\n", mtime=str(target.stat().st_mtime_ns), hash="0" * 64)[0], 409, "a hash outranks the time")
        for wrong in (None, 5, ""):
            self.assertEqual(put(text="lost\n", hash=wrong)[0], 409, repr(wrong))
        self.assertEqual(target.read_text(encoding="utf-8"), "again\n")

    def test_the_content_is_the_bytes_so_an_edited_line_ending_or_bom_counts(self):
        path = self.root / "win.md"
        path.write_bytes(b"a\r\nb\r\n")
        _, read = self.get("/api/file?path=win.md")
        path.write_bytes(b"a\nb\n")
        self.assertEqual(self.core.handle("PUT", "/api/file", {"path": "win.md", "text": "x", "hash": read["hash"]})[0], 409)
        status, made = self.core.handle("POST", "/api/file", {"path": "made.md", "text": "a\n"})
        self.assertEqual((status, made["hash"]), (201, hashlib.sha256(b"a\n").hexdigest()))

    def test_a_large_folder_is_listed_up_to_a_limit_that_the_answer_names(self):
        deep = self.root / "a" / "b"
        deep.mkdir(parents=True)
        for n in range(30):
            (deep / f"{n:02}.md").write_text("x", encoding="utf-8")
        whole = self.get("/api/project")[1]
        self.assertNotIn("treeTruncated", whole, "nothing was left out")
        names = [item["name"] for item in whole["tree"]]
        self.assertEqual((len(names), names[0], names[-1]), (33, "a/b/00.md", "sub/n.md"))
        self.core.max_files = 8
        cut = self.get("/api/project")[1]
        self.assertEqual(cut["treeTruncated"], 8)
        names = [item["name"] for item in cut["tree"]]
        self.assertLessEqual(len(names), 8)
        self.assertLess({"report.md", "refs.bib", "sub/n.md"}, set(names), "the files near the top come first")
        self.assertEqual(names, sorted(names), "in the usual order")
        self.core.max_files = 0
        self.assertEqual((self.get("/api/project")[1]["tree"], self.get("/api/project")[1]["treeTruncated"]), ([], 0))

    def test_a_listing_stops_looking_at_the_limit(self):
        for n in range(20):
            (self.root / f"d{n:02}" / "x" / "y").mkdir(parents=True)
        self.core.max_files, looked, scandir = 10, [], os.scandir
        with mock.patch("pdfmd_serve.core.os.scandir", lambda folder: looked.append(str(folder)) or scandir(folder)):
            self.assertEqual(self.get("/api/project")[1]["treeTruncated"], 10)
        self.assertLessEqual(len(looked), 10, "empty folders count too, or a home folder is walked for ever")

    def test_a_text_over_the_limit_is_not_read_and_the_answer_names_the_setting(self):
        self.core.max_file_bytes = 10
        (self.root / "ten.md").write_text("0123456789", encoding="utf-8")
        (self.root / "more.md").write_text("0123456789a", encoding="utf-8")
        self.assertEqual(self.get("/api/file?path=ten.md")[0], 200)
        for route in ("file", "outline"):
            with mock.patch.object(Path, "read_bytes", side_effect=AssertionError("it was read")), \
                    mock.patch.object(Path, "read_text", side_effect=AssertionError("it was read")):
                status, answer = self.get(f"/api/{route}?path=more.md")
            self.assertEqual((status, answer["code"]), (413, "file_too_large"), route)
            self.assertIn("serve-max-file-mb", answer["error"])

    def test_a_file_replaced_while_it_is_read_is_not_overwritten_by_the_next_save(self):
        # another program replaces the file between the read of its bytes and the version the answer carries (review finding G4.2)
        target = self.root / "report.md"
        old_text = target.read_text(encoding="utf-8")
        real_read_bytes = Path.read_bytes

        def read_then_replaced(path):
            data = real_read_bytes(path)
            if path == target:
                replacement = target.with_name("report.md.new")
                replacement.write_text("# Written by another program\n", encoding="utf-8")
                stamp = target.stat().st_mtime_ns + 5_000_000_000      # a clearly newer mtime, whatever the clock's resolution
                os.utime(replacement, ns=(stamp, stamp))
                os.replace(replacement, target)
            return data

        with mock.patch.object(Path, "read_bytes", read_then_replaced):
            status, read = self.get("/api/file?path=report.md")
        self.assertEqual((status, read["text"]), (200, old_text), "the bytes read are the old file's")
        status, refused = self.core.handle("PUT", "/api/file", {"path": "report.md", "text": "edited old text", "mtime": read["mtime"]})
        self.assertEqual((status, refused.get("code")), (409, "conflict"), "the version must not authorise overwriting the replacement")
        self.assertEqual(target.read_text(encoding="utf-8"), "# Written by another program\n")

    def test_a_save_keeps_the_line_endings_and_the_bom(self):
        (self.root / "win.md").write_bytes(b"\xef\xbb\xbf# A\r\n\r\ntext\r\n")
        _, read = self.get("/api/file?path=win.md")
        self.assertEqual((read["lineEnding"], read["encoding"]), ("crlf", "utf-8-sig"))
        self.assertNotIn("\r", read["text"])
        self.core.handle("PUT", "/api/file", {"path": "win.md", "text": read["text"] + "more\n", "mtime": read["mtime"]})
        self.assertEqual((self.root / "win.md").read_bytes(), b"\xef\xbb\xbf# A\r\n\r\ntext\r\nmore\r\n")

    def test_a_save_keeps_mixed_line_endings_and_inherits_the_nearest(self):
        path = self.root / "mixed.md"
        original = b"\xef\xbb\xbffirst\r\nsecond\nthird\r\nlast"
        for text, expected in (
            ("first\nsecond\nthird\nlast", original),
            ("first\nsecond edited\nthird\nlast", b"\xef\xbb\xbffirst\r\nsecond edited\nthird\r\nlast"),
            ("first\none\ntwo\nthree\nsecond\nthird\nlast\nend",
             b"\xef\xbb\xbffirst\r\none\r\ntwo\r\nthree\nsecond\nthird\r\nlast\r\nend"),
            ("first\nthird\nlast", b"\xef\xbb\xbffirst\r\nthird\r\nlast"),
        ):
            with self.subTest(text=text):
                path.write_bytes(original)
                status, opened = self.get("/api/file?path=mixed.md")
                self.assertEqual(status, 200)
                status, result = self.core.handle("PUT", "/api/file", {"path": path.name, "text": text, "mtime": opened["mtime"]})
                self.assertEqual(status, 200, result)
                self.assertEqual(path.read_bytes(), expected)

    def test_a_save_can_give_every_line_the_same_end(self):
        path = self.root / "mixed.md"
        original = b"\xef\xbb\xbffirst\r\nsecond\nthird \xf0\x9f\x98\x80\r\nlast"
        for convert, expected in (("lf", original.replace(b"\r\n", b"\n")), ("crlf", original.replace(b"\r\n", b"\n").replace(b"\n", b"\r\n"))):
            with self.subTest(convert):
                path.write_bytes(original)
                _, read = self.get("/api/file?path=mixed.md")
                self.assertEqual((read["lineEnding"], read["mixedLineEndings"]), ("crlf", True))
                status, saved = self.core.handle("PUT", "/api/file", {"path": "mixed.md", "text": read["text"], "hash": read["hash"], "convertLineEnding": convert})
                self.assertEqual((status, path.read_bytes()), (200, expected))
                self.assertEqual((saved["lineEnding"], saved["mixedLineEndings"]), (convert, False))
                _, again = self.get("/api/file?path=mixed.md")
                self.assertEqual((again["text"], again["hash"]), (read["text"], saved["hash"]), "the text is the same, the version is the new one")
        for wrong in ("cr", "", 1, ["lf"], {"lf": 1}):
            with self.subTest(wrong=wrong):
                before = path.read_bytes()
                status, refused = self.core.handle("PUT", "/api/file", {"path": "mixed.md", "text": "x", "hash": saved["hash"], "convertLineEnding": wrong})
                self.assertEqual((status, path.read_bytes()), (400, before), refused)
        for data, ends in ((b"", ("lf", False)), (b"one", ("lf", False)), (b"a\nb\n", ("lf", False)), (b"a\r\nb\r\n", ("crlf", False))):
            path.write_bytes(data)
            _, read = self.get("/api/file?path=mixed.md")
            self.assertEqual((read["lineEnding"], read["mixedLineEndings"]), ends, data)

    def test_a_save_can_give_or_take_the_bom(self):
        path, bom = self.root / "bom.md", b"\xef\xbb\xbf"
        text = b"one\r\ntwo\n"
        for before, convert, after in ((text, "utf-8-sig", bom + text), (bom + text, "utf-8", text), (bom + text, "utf-8-sig", bom + text), (text, "utf-8", text)):
            with self.subTest(before=before, convert=convert):
                path.write_bytes(before)
                _, read = self.get("/api/file?path=bom.md")
                status, saved = self.core.handle("PUT", "/api/file", {"path": "bom.md", "text": read["text"], "hash": read["hash"], "convertEncoding": convert})
                self.assertEqual((status, path.read_bytes(), saved["encoding"]), (200, after, convert), "and each line keeps its end")
        for wrong in ("utf-16", "", 8, ["utf-8"]):
            with self.subTest(wrong=wrong):
                status, _ = self.core.handle("PUT", "/api/file", {"path": "bom.md", "text": "x", "hash": saved["hash"], "convertEncoding": wrong})
                self.assertEqual((status, path.read_bytes()), (400, text))

    def test_a_file_in_another_encoding_is_read_as_told_and_converted(self):
        path, text = self.root / "old.md", "# Отчёт\nтекст\n"
        old = text.replace("\n", "\r\n").encode("cp1251")
        path.write_bytes(old)
        status, refused = self.get("/api/file?path=old.md")
        self.assertEqual((status, refused["code"], refused["utf16"]), (415, "not_text", False))
        status, read = self.get("/api/file?path=old.md&encoding=windows-1251")
        self.assertEqual((status, read["text"], read["encoding"], read["lineEnding"], read["mixedLineEndings"]), (200, text, "windows-1251", "crlf", False))
        self.assertEqual(path.read_bytes(), old, "reading changes nothing")
        for wrong, code in (("no-such-thing", 400), ("zip", 400), ("hex", 400), ("ascii", 415), ("utf-8", 415), ("a%00b", 415)):
            with self.subTest(wrong=wrong):
                self.assertEqual(self.get("/api/file?path=old.md&encoding=" + wrong)[0], code)
        status, saved = self.core.handle("PUT", "/api/file", {"path": "old.md", "text": read["text"], "hash": read["hash"], "lineEnding": read["lineEnding"], "convertEncoding": "utf-8"})
        self.assertEqual((status, path.read_bytes(), saved["encoding"]), (200, text.replace("\n", "\r\n").encode("utf-8"), "utf-8"))
        status, again = self.get("/api/file?path=old.md&encoding=windows-1251")
        self.assertEqual((again["text"], again["encoding"]), (text, "utf-8"), "a file that is UTF-8 is read as that, whatever is asked for")
        path.write_bytes(text.encode("utf-16"))
        self.assertTrue(self.get("/api/file?path=old.md")[1]["utf16"])
        self.assertEqual(self.get("/api/file?path=old.md&encoding=utf-16")[1]["text"], text)
        path.write_bytes(text.encode("mac_cyrillic"))
        self.assertEqual(self.get("/api/file?path=old.md&encoding=x-mac-cyrillic")[1]["text"], text)

    def test_the_encoding_to_try_first_is_the_pc_s_own(self):
        path = self.root / "old.md"
        for page, data, likely in ((0, "Отчёт".encode("cp1251"), ""), (1251, "Отчёт".encode("cp1251"), "windows-1251"), (1252, "Käse".encode("cp1252"), "windows-1252"),
                                   (1252, b"a\x81b\xff", ""), (932, "日本".encode("shift_jis"), "shift_jis"), (65001, b"\xff\xe9", ""), (99999, b"\xff\xe9", ""),
                                   (1251, "Отчёт".encode("utf-16"), "utf-16")):
            with self.subTest(page=page, data=data), mock.patch("pdfmd_serve.core.windows_code_page", return_value=page):
                path.write_bytes(data)
                status, refused = self.get("/api/file?path=old.md")
                self.assertEqual((status, refused["likely"]), (415, likely))

    @unittest.skipUnless(os.name == "nt", "Windows has code pages")
    def test_windows_says_its_code_page(self):
        from pdfmd_serve.core import windows_code_page
        self.assertGreater(windows_code_page(), 0)

    def test_a_new_file_never_overwrites(self):
        status, made = self.core.handle("POST", "/api/file", {"path": "deep/new.md", "text": "a\nb"})
        self.assertEqual(status, 201)
        self.assertEqual((self.root / "deep" / "new.md").read_text(encoding="utf-8"), "a\nb")
        self.assertEqual(self.core.handle("POST", "/api/file", {"path": "deep/new.md", "text": "x"})[0], 409)
        self.assertEqual((self.root / "deep" / "new.md").read_text(encoding="utf-8"), "a\nb")
        self.assertEqual(self.core.handle("PUT", "/api/file", {"path": "ghost.md", "text": "x", "mtime": "1"})[0], 404)

    def test_a_file_that_is_written_again_gets_its_bom_and_line_endings(self):
        path = self.root / "win.md"
        original = b"\xef\xbb\xbf# A\r\n\r\ntext\r\n"
        path.write_bytes(original)
        _, read = self.get("/api/file?path=win.md")
        form = {"encoding": read["encoding"], "lineEnding": read["lineEnding"]}
        path.unlink()
        status, made = self.core.handle("POST", "/api/file", {"path": "win.md", "text": read["text"], **form})
        self.assertEqual((status, path.read_bytes(), made["hash"]), (201, original, read["hash"]))
        path.write_bytes("# A".encode("utf-16"))           # no text any more: what is there says nothing about the text that takes its place
        refused = self.core.handle("PUT", "/api/file", {"path": "win.md", "text": read["text"], "hash": made["hash"], **form})[1]
        status, saved = self.core.handle("PUT", "/api/file", {"path": "win.md", "text": read["text"], "hash": refused["hash"], **form})
        self.assertEqual((status, path.read_bytes(), saved["hash"]), (200, original, read["hash"]))

    def test_the_form_a_client_sends_is_checked_and_a_saved_file_keeps_its_own(self):
        for form in ({"encoding": "utf-16"}, {"lineEnding": "cr"}, {"encoding": 8}, {"lineEnding": ["lf"]}):
            with self.subTest(form):
                self.assertEqual(self.core.handle("POST", "/api/file", {"path": "form.md", "text": "a", **form})[0], 400)
                self.assertFalse((self.root / "form.md").exists())
        path = self.root / "unix.md"
        path.write_bytes(b"one\ntwo\n")
        _, read = self.get("/api/file?path=unix.md")
        self.core.handle("PUT", "/api/file", {"path": "unix.md", "text": "one\ntwo\nthree\n", "hash": read["hash"], "encoding": "utf-8-sig", "lineEnding": "crlf"})
        self.assertEqual(path.read_bytes(), b"one\ntwo\nthree\n")

    def test_nothing_outside_the_folder_is_reachable(self):
        outside = self.root.parent / "secret.md"
        outside.write_text("secret", encoding="utf-8")
        for name in ("../secret.md", str(outside), "sub/../../secret.md", ".git/config"):
            status, answer = self.get("/api/file?path=" + name.replace("&", "%26"))
            self.assertEqual((status, answer.get("code")), (403, "outside"), name)
            self.assertEqual(self.core.handle("PUT", "/api/file", {"path": name, "text": "x", "mtime": "1"})[0], 403, name)
            self.assertEqual(self.core.handle("POST", "/api/file", {"path": name, "text": "x"})[0], 403, name)
        if can_symlink():
            os.symlink(outside, self.root / "link.md")
            self.assertEqual(self.get("/api/file?path=link.md")[0], 403, "a symlink out of the folder")

    def test_errors_are_json_with_the_api_number(self):
        for method, target, body, code in (("GET", "/api/nothing", None, 404), ("DELETE", "/api/project", None, 405),
                                          ("POST", "/api/render", b"{not json", 400), ("POST", "/api/file", b"[1]", 400),
                                          ("GET", "/api/file", None, 400), ("GET", "/api/file?path=ghost.md", None, 404)):
            status, answer = self.core.handle(method, target, body)
            self.assertEqual((status, answer["api"]), (code, API_VERSION), (method, target))
            self.assertTrue(answer["error"] and answer["code"])

    def test_a_binary_file_is_not_text(self):
        (self.root / "x.png").write_bytes(b"\x89PNG\xff\xfe\x00")
        self.assertEqual(self.get("/api/file?path=x.png")[0], 415)

    def test_a_binary_file_is_neither_read_in_an_encoding_nor_written_over(self):
        # "Convert to UTF-8" wrote a Word file anew as the letters its bytes are in Latin-1
        zipped = b"PK\x03\x04\x14\x00\x08\x08\xf2\xe9word/document.xml"
        for name, data in (("w.docx", zipped), ("old.doc", b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"), ("photo.xyz", b"\xff\xd8\xff\xe0JFIF"), ("data.bin", b"ab\x00\xff\xfecd")):
            path = self.root / name
            path.write_bytes(data)
            for query in ("", "&encoding=iso-8859-1", "&encoding=windows-1251"):
                with self.subTest(name=name, query=query):
                    status, refused = self.get(f"/api/file?path={name}{query}")
                    self.assertEqual((status, refused["code"]), (415, "binary"))
        for name in ("w.docx", "old.doc", "photo.xyz"):
            path = self.root / name
            old = path.read_bytes()
            with self.subTest(written=name):
                status, refused = self.core.handle("PUT", "/api/file", {"path": name, "text": old.decode("latin-1"), "mtime": str(path.stat().st_mtime_ns), "convertEncoding": "utf-8"})
                self.assertEqual((status, refused["code"], path.read_bytes()), (415, "binary", old))
        text = "Отчёт и текст\n"
        for encoding, data in (("utf-16", text.encode("utf-16")), ("utf-16-le", "\xff\xe9 text\n".encode("utf-16-le")), ("utf-32", text.encode("utf-32"))):
            with self.subTest(wide=encoding):
                (self.root / "wide.txt").write_bytes(data)
                self.assertEqual(self.get("/api/file?path=wide.txt&encoding=" + encoding)[1].get("text"), data.decode(encoding))


class Unsaved(unittest.TestCase):
    """A text that nobody has saved yet waits in a folder of its own, and its first save takes it and what was put in to the place chosen."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name).resolve()
        self.place, self.home = self.base / "data" / "unsaved", self.base / "Thesis"
        self.home.mkdir()
        self.folder = unsaved.new_folder(self.place)

    def put(self, name, data):
        path = self.folder / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data if isinstance(data, bytes) else data.encode("utf-8"))

    def keep(self, document_of=lambda path: None, **body):
        return unsaved.keep(self.folder, {"file": str(self.home / "report.md"), **body}, document_of=document_of, write_bytes=lambda path, data: path.write_bytes(data))

    def refused(self, **body):
        with self.assertRaises(ApiError) as caught:
            self.keep(**body)
        return caught.exception.code

    def text(self, name="report.md"):
        return (self.home / name).read_text(encoding="utf-8")

    def test_the_text_goes_with_what_was_put_in(self):
        self.put("untitled.md", "# A\r\n\n![](images/untitled-1.png) and [b](untitled-2.md)\n")
        self.put("untitled-2.md", "back to [a](untitled.md), not my-untitled.md or untitled.md.txt\n")
        self.put("untitled-3.md", "")
        self.put("images/untitled-1.png", b"one")
        for made in ("untitled.pdf", "untitled.docx", "untitled-2.html", "untitled.20260924-091500.md.bak", ".DS_Store"):
            self.put(made, "made")
        answer = self.keep()
        self.assertEqual((answer["folder"], answer["file"]), (str(self.home), "report.md"))
        self.assertEqual(answer["names"], {"untitled.md": "report.md", "untitled-2.md": "untitled-2.md", "images/untitled-1.png": "images/untitled-1.png"})
        self.assertEqual(sorted(path.relative_to(self.home).as_posix() for path in self.home.rglob("*") if path.is_file()),
                         ["images/untitled-1.png", "report.md", "untitled-2.md"], "not what a build made, a backup or an empty text")
        self.assertEqual((self.home / "report.md").read_bytes(), (self.folder / "untitled.md").read_bytes(), "the bytes stay, each line end too")
        self.assertEqual(self.text("untitled-2.md"), "back to [a](report.md), not my-untitled.md or untitled.md.txt\n")
        self.assertTrue(self.folder.is_dir(), "it is only taken away when it is told so")

    def test_nothing_there_is_written_over(self):
        for name, data in (("images/a b.png", b"theirs"), ("images/same.png", b"same"), ("data/t.csv", b"x,y\n")):
            (self.home / name).parent.mkdir(exist_ok=True)
            (self.home / name).write_bytes(data)
        self.put("untitled.md", 'one ![](images/a b.png) ![](images/a%20b.png) ![](images/same.png) ![](./images/a%20b.png)\n\n::: {.csv file="data/t.csv"}\n:::\n')
        self.put("images/a b.png", b"mine")
        self.put("images/same.png", b"same")
        self.put("data/t.csv", b"1,2\n")
        self.keep()
        self.assertEqual(self.text(), 'one ![](images/a b-2.png) ![](images/a%20b-2.png) ![](images/same.png) ![](./images/a%20b-2.png)\n\n::: {.csv file="data/t-2.csv"}\n:::\n')
        self.assertEqual([(self.home / name).read_bytes() for name in ("images/a b.png", "images/a b-2.png", "images/same.png", "data/t.csv", "data/t-2.csv")],
                         [b"theirs", b"mine", b"same", b"x,y\n", b"1,2\n"])

    def test_a_place_that_is_taken_or_wrong_is_refused(self):
        self.put("untitled.md", "mine")
        (self.home / "report.md").write_text("theirs", encoding="utf-8")
        self.assertEqual(self.refused(), "exists")
        self.assertEqual(self.text(), "theirs")
        self.keep(replace=True)
        self.assertEqual(self.text(), "mine")
        for body, code in (({"file": "report.md"}, "body"), ({"file": ""}, "body"), ({"file": str(self.home / "no" / "x.md")}, "no_folder"), ({"file": str(self.home)}, "body"),
                           ({"file": str(self.folder / "x.md")}, "body"), ({"path": "none.md"}, "no_file"), ({"path": "../../../Thesis/report.md"}, "outside")):
            self.assertEqual(self.refused(**body), code, body)

    def test_a_save_that_breaks_off_leaves_nothing(self):
        self.put("untitled.md", "mine")
        self.put("images/a.png", b"one")
        (self.home / "report.md").write_text("theirs", encoding="utf-8")

        def full(path, data):
            if path.suffix == ".png":
                raise OSError(28, "No space left on device")
            path.write_bytes(data)

        for name in ("report.md", "new.md"):
            with self.assertRaises(OSError):
                unsaved.keep(self.folder, {"file": str(self.home / name), "replace": True}, document_of=lambda path: None, write_bytes=full)
        self.assertEqual([path.name for path in self.home.iterdir() if path.is_file()], ["report.md"])
        self.assertEqual(self.text(), "theirs")

    def test_a_part_has_its_pictures_beside_its_document(self):
        parts, document = self.home / "parts", self.home / "thesis.md"
        parts.mkdir()
        document.write_text("", encoding="utf-8")
        self.put("untitled.md", "![](images/a.png)\n")
        self.put("images/a.png", b"one")
        answer = self.keep(document_of=lambda path: document, file=str(parts / "10-start.md"))
        self.assertEqual((answer["folder"], answer["file"], answer["names"]["images/a.png"]), (str(self.home), "parts/10-start.md", "images/a.png"))
        self.assertTrue((self.home / "images" / "a.png").is_file())

    def test_only_an_unsaved_text_can_be_taken_away(self):
        core = Core(self.folder, unsaved=self.place, tabs=self.base / "tabs", pins=self.base / "pins")
        project = core.handle("GET", "/api/project")[1]
        self.assertEqual((project["name"], project["unsaved"]), ("Untitled", True))
        core.handle("PUT", "/api/tabs", {"open": ["untitled.md"], "front": "untitled.md"})
        self.assertEqual(core.handle("POST", "/api/unsaved", {"file": str(self.home / "x.md")})[0], 405, "the page cannot write outside the folder")
        self.assertEqual(core.handle("DELETE", "/api/unsaved")[0], 200)
        self.assertEqual((self.folder.exists(), self.place.is_dir(), list((self.base / "tabs").iterdir())), (False, True, []))
        self.assertEqual(Core(self.home).handle("DELETE", "/api/unsaved")[1]["code"], "saved")
        self.assertNotIn("unsaved", Core(self.home).handle("GET", "/api/project")[1])
        self.assertTrue(self.home.is_dir())


class ExcerptHandlers(Folder):
    def test_excerpt_response_fields_are_owned_by_the_api(self):
        target = "/api/excerpts"
        fields = {"api": 99, "ok": False, "id": 7}
        record = {**fields, "kind": "remark", "note": "A saved note"}
        path = self.root / "excerpts.json"

        def request(method, route, body=None):
            if transport == "handler":
                status, answer = self.core.handle(method, route, body)
                return status < 400, answer
            done = subprocess.run([sys.executable, str(ROOT / "scripts" / "pdfmd"), "--api", method, route,
                                   *([json.dumps(body)] if body is not None else [])], cwd=self.root,
                                  capture_output=True, timeout=30)
            return done.returncode == 0, json.loads(done.stdout)

        for transport in ("handler", "--api"):
            with self.subTest(transport=transport):
                path.write_text(json.dumps({"pdfmd-excerpts": 1, "next-id": 8, "sources": {},
                                            "excerpts": [record]}), encoding="utf-8")
                ok, edited = request("PUT", target + "?id=7", {"note": "Edited"})
                self.assertTrue(ok, edited)
                self.assertEqual(edited, {**record, "api": API_VERSION, "note": "Edited"})
                ok, rejected = request("POST", target, {**fields, "kind": "remark"})
                self.assertFalse(ok, rejected)
                self.assertEqual((rejected["api"], rejected["code"]), (API_VERSION, "body"))
                ok, made = request("POST", target, {"kind": "remark", "note": "New"})
                self.assertTrue(ok, made)
                self.assertEqual(made, {"api": API_VERSION, "id": 8, "markers": ["[@x:8]"]})
                ok, listing = request("GET", target)
                self.assertTrue(ok, listing)
                self.assertEqual(listing["api"], API_VERSION)
                self.assertEqual(listing["record"]["excerpts"][0], {**record, "note": "Edited"})

    def test_excerpt_requests_and_cli_share_the_record_operations(self):
        document = self.root / "report.md"
        source = self.root / "sub" / "source.pdf"
        source.write_bytes(b"%PDF-1.4 synthetic")

        def api(method, target, body=None, status=200):
            actual, answer = self.core.handle(method, target, body)
            self.assertEqual(actual, status, answer)
            self.assertEqual(answer["api"], API_VERSION)
            return answer

        source_request = {"key": "a", "file": "sub/source.pdf", "pages": [[2, "41"]]}
        api("POST", "/api/excerpts/sources", source_request, status=201)
        made = api("POST", "/api/excerpts", {"key": "a", "parts": [{"pdf-page": 2, "text": "Café",
                   "text-from": "pdf", "boxes": [[1, 2, 3, 4]]}]}, status=201)
        self.assertEqual(made["markers"], ["[@x:1]", "[@a#1]"])
        self.assertEqual(api("PUT", "/api/excerpts?id=1", {"note": "A note"})["page"], "41")
        document.write_text("Cited [@a#1].\n", encoding="utf-8")
        listing = api("GET", "/api/excerpts")
        self.assertEqual(listing["record"]["excerpts"][0]["note"], "A note")
        self.assertEqual(listing["locations"][0]["file"], "report.md")
        self.assertEqual(listing["locations"][0]["id"], 1)
        self.assertEqual(listing["problems"], api("GET", "/api/excerpts/check")["problems"])
        self.assertIn("excerpt-box", {item["code"] for item in listing["problems"]})
        api("DELETE", "/api/excerpts?id=1", status=409)
        api("PUT", "/api/excerpts?id=0", {"note": "A note"}, status=400)
        api("PUT", "/api/excerpts?id=7", {"note": "A note"}, status=404)

        def cli(method, target, body=None):
            return subprocess.run([sys.executable, str(ROOT / "scripts" / "pdfmd"), "--api", method, target,
                                   *([json.dumps(body)] if body is not None else [])], cwd=self.root,
                                  capture_output=True, timeout=30)

        for target, expected in (("/api/excerpts", listing), ("/api/excerpts/check", api("GET", "/api/excerpts/check"))):
            done = cli("GET", target)
            self.assertEqual(done.returncode, 0, done.stderr)
            self.assertEqual(json.loads(done.stdout), expected)
        done = cli("GET", "/api/source?key=a")
        self.assertEqual((done.returncode, done.stdout), (0, source.read_bytes()), done.stderr)
        done = cli("DELETE", "/api/excerpts?id=1", {"detach": True})
        self.assertEqual((done.returncode, json.loads(done.stdout)["removed"]), (0, 1), done.stderr)
        self.assertEqual(document.read_text(encoding="utf-8"), "Cited [@a, p. 41].\n")
        done = cli("POST", "/api/excerpts/sources", source_request)
        self.assertEqual((done.returncode, json.loads(done.stdout)["pages"]), (0, [[2, "41"]]), done.stderr)
        done = cli("POST", "/api/excerpts", {"key": "a"})
        self.assertEqual((done.returncode, json.loads(done.stdout)["id"]), (0, 2), done.stderr)
        done = cli("PUT", "/api/excerpts?id=2", {"note": "Edited from the API command"})
        self.assertEqual((done.returncode, json.loads(done.stdout)["note"]), (0, "Edited from the API command"), done.stderr)
        self.assertEqual(api("GET", "/api/excerpts")["record"]["excerpts"], [
            {key: value for key, value in json.loads(done.stdout).items() if key != "api"}
        ])

    def test_excerpt_paths_outside_the_project_are_refused(self):
        outside = self.root.parent / "outside.pdf"
        outside.write_bytes(b"%PDF-1.4 private")
        sources = "/api/excerpts/sources"
        self.assertEqual(self.core.handle("POST", sources, {"key": "a", "file": "../outside.pdf"})[0], 403)
        record = self.root / "excerpts.json"
        record.write_text(json.dumps({"pdfmd-excerpts": 1, "next-id": 1, "excerpts": [],
                                     "sources": {"a": {"file": str(outside)}}}), encoding="utf-8")
        for method, target, body in (("GET", "/api/excerpts", None), ("GET", "/api/excerpts/check", None),
                                     ("GET", "/api/source?key=a", None), ("POST", "/api/excerpts", {"key": "a"})):
            status, answer = self.core.handle(method, target, body)
            self.assertEqual((status, answer.get("code")), (403, "outside"), answer)
            self.assertNotIn(str(outside), json.dumps(answer))
        other = self.root.parent / "outside.json"
        other.write_text("private", encoding="utf-8")
        folder = self.root / "sub"
        (folder / ".pdfmd").mkdir()
        (folder / ".pdfmd" / "config.yaml").write_text("options: {excerpts: ../../outside.json}\n", encoding="utf-8")
        self.assertEqual(Core(folder).handle("GET", "/api/excerpts")[0], 403)

    def test_source_http_handler_sends_only_the_requested_pdf_bytes(self):
        from pdfmd_serve.shell import Handler

        contents = b"%PDF-1.4 synthetic"
        (self.root / "named.pdf").write_bytes(contents)
        self.core.handle("POST", "/api/excerpts/sources", {"key": "a", "file": "named.pdf"})
        request = Handler.__new__(Handler)
        request.path, request.command, request.wfile = "/api/source?key=a", "GET", io.BytesIO()
        request.server = SimpleNamespace(core=self.core, token="test", hosts={"localhost:1234"},
                                         server_address=("127.0.0.1", 1234))
        request.headers = {"Host": "localhost:1234", "Range": "bytes=1-4"}
        request.send_head, request.send_json, request.send = mock.Mock(), mock.Mock(), mock.Mock()
        request.handle_any()
        self.assertEqual(request.send.call_args.args[0], 403)
        request.send_head.assert_not_called()
        request.headers["Authorization"] = "Bearer test"
        request.handle_any()
        request.send_head.assert_called_once_with(206, 4, "application/pdf",
                                                  {"Accept-Ranges": "bytes", "Content-Range": f"bytes 1-4/{len(contents)}"})
        self.assertEqual(request.wfile.getvalue(), b"PDF-")
        request.headers["Range"] = "bytes=100-"
        request.handle_any()
        status, body, headers = request.send_json.call_args.args
        self.assertEqual((status, body["code"], headers["Content-Range"]), (416, "range", f"bytes */{len(contents)}"))

    def test_concurrent_excerpt_writes_use_the_command_lock(self):
        from pdfmd_excerpts.record import locked

        record = self.root / "excerpts.json"
        with ThreadPoolExecutor(max_workers=2) as pool:
            with locked(record):
                writes = [pool.submit(self.core.handle, "POST", "/api/excerpts", {"key": "a"}) for _ in range(2)]
                self.assertFalse(any(item.done() for item in writes))
            answers = [item.result(timeout=15) for item in writes]
        self.assertEqual([status for status, _ in answers], [201, 201], answers)
        self.assertEqual(sorted(answer["id"] for _, answer in answers), [1, 2])
        self.assertEqual(json.loads(record.read_text(encoding="utf-8"))["next-id"], 3)


class PreviewCopies(Folder):
    def test_existing_hidden_copy_is_preserved(self):
        existing = self.root / ".pdfmd-live-report.md"
        existing.write_text("keep\n", encoding="utf-8")
        with self.core.document_file(self.root / "report.md", self.root, "unsaved\n") as copy:
            self.assertNotEqual(copy, existing)
            self.assertEqual(copy.parent, self.root)
            self.assertEqual(copy.suffix, ".md")
            self.assertEqual(copy.read_text(encoding="utf-8"), "unsaved\n")
        self.assertFalse(copy.exists())
        self.assertEqual(existing.read_text(encoding="utf-8"), "keep\n")

    @unittest.skipUnless(can_symlink(), "needs symbolic links")
    def test_existing_symlink_and_its_target_are_preserved(self):
        victim = self.root.parent / "victim.md"
        victim.write_text("keep\n", encoding="utf-8")
        existing = self.root / ".pdfmd-live-report.md"
        existing.symlink_to(victim)
        with self.core.document_file(self.root / "report.md", self.root, "unsaved\n"):
            self.assertEqual(victim.read_text(encoding="utf-8"), "keep\n")
        self.assertTrue(existing.is_symlink())
        self.assertEqual(victim.read_text(encoding="utf-8"), "keep\n")

    def test_overlapping_renders_get_independent_copies_and_cleanup(self):
        with self.core.document_file(self.root / "report.md", self.root, "first\n") as first:
            with self.core.document_file(self.root / "report.md", self.root, "second\n") as second:
                self.assertNotEqual(first, second)
                self.assertEqual(first.read_text(encoding="utf-8"), "first\n")
                self.assertEqual(second.read_text(encoding="utf-8"), "second\n")
            self.assertFalse(second.exists())
            self.assertEqual(first.read_text(encoding="utf-8"), "first\n")
        self.assertFalse(first.exists())

    @unittest.skipUnless(can_symlink(), "needs symbolic links")
    def test_exclusive_creation_skips_a_symlink_collision(self):
        victim = self.root.parent / "victim.md"
        victim.write_text("keep\n", encoding="utf-8")
        collision = self.root / ".pdfmd-live-occupied-report.md"
        collision.symlink_to(victim)
        with mock.patch("tempfile._get_candidate_names", return_value=iter(("occupied", "fresh"))):
            with self.core.document_file(self.root / "report.md", self.root, "unsaved\n") as copy:
                self.assertEqual(copy.name, ".pdfmd-live-fresh-report.md")
        self.assertTrue(collision.is_symlink())
        self.assertEqual(victim.read_text(encoding="utf-8"), "keep\n")

    def test_cleanup_leaves_a_replacement_file_alone(self):
        with self.core.document_file(self.root / "report.md", self.root, "unsaved\n") as copy:
            copy.rename(self.root / "moved.md")
            copy.write_text("replacement\n", encoding="utf-8")
        self.assertEqual(copy.read_text(encoding="utf-8"), "replacement\n")

    def test_exception_cleans_up_its_copy(self):
        with self.assertRaisesRegex(RuntimeError, "filter failed"):
            with self.core.document_file(self.root / "report.md", self.root, "unsaved\n") as copy:
                raise RuntimeError("filter failed")
        self.assertFalse(copy.exists())

    def test_unwritable_folder_falls_back_and_cleans_up(self):
        with mock.patch("pdfmd_serve.core.tempfile.NamedTemporaryFile", side_effect=PermissionError):
            with self.core.document_file(self.root / "report.md", self.root, "unsaved\n") as copy:
                self.assertNotEqual(copy.parent, self.root)
                self.assertEqual(copy.read_text(encoding="utf-8"), "unsaved\n")
        self.assertFalse(copy.exists())

    @unittest.skipUnless(PANDOC, "needs Pandoc")
    def test_warnings_keep_the_source_name(self):
        @contextlib.contextmanager
        def filters(document, metadata):
            print(f"WARN  {document}: sample warning", file=sys.stderr)
            yield []
        status, answer = Core(self.root, filters=filters).handle(
            "POST", "/api/render", {"path": "report.md", "text": "unsaved\n"})
        self.assertEqual(status, 200, answer)
        self.assertEqual(answer["warnings"], ["WARN  report.md: sample warning"])

    @unittest.skipUnless(PANDOC, "needs Pandoc")
    @unittest.skipUnless(can_symlink(), "needs symbolic links")
    def test_cli_preview_preserves_existing_symlink(self):
        victim = self.root.parent / "victim.md"
        victim.write_text("keep\n", encoding="utf-8")
        existing = self.root / ".pdfmd-live-report.md"
        existing.symlink_to(victim)
        env = {**os.environ, "PDFMD_CONFIG": "", "PDFMD_NO_PROMPT": "1",
               **{key: str(self.root.parent / key) for key in ("XDG_CONFIG_HOME", "XDG_CACHE_HOME", "XDG_DATA_HOME")}}
        done = subprocess.run([sys.executable, str(ROOT / "scripts" / "pdfmd"), "--api", "POST", "/api/render",
                               json.dumps({"path": "report.md", "text": "# Unsaved\n"})],
                              cwd=self.root, env=env, stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("Unsaved", json.loads(done.stdout)["html"])
        self.assertTrue(existing.is_symlink())
        self.assertEqual(victim.read_text(encoding="utf-8"), "keep\n")


class Render(Folder):
    @unittest.skipUnless(PANDOC, "needs Pandoc")
    def test_the_authors_of_a_kit_are_shown_by_name(self):
        # a kit arranges its own title block, so its authors stay {name, affiliation}, which a template prints as "true"
        (self.root / "k").mkdir()
        (self.root / "k" / ".kit").write_text("kit-format: 1\nname: k\npackage: k\n", encoding="utf-8")
        (self.root / "k" / "k.sty").write_text("\\ProvidesPackage{k}\n", encoding="utf-8")
        people = "author:\n  - name: Ann *Able*\n    affiliation: 1\n  - name: Bob Baker\n  - Cy Plain\n"
        for kit in ("", "pdfmd-options:\n  kit: ./k\n"):
            with self.subTest(kit=kit):
                done = subprocess.run([sys.executable, str(ROOT / "scripts" / "pdfmd"), "--api", "POST", "/api/render",
                                       json.dumps({"path": "report.md", "text": f"---\n{kit}title: T\n{people}---\n\nText.\n"})],
                                      cwd=self.root, env={**os.environ}, stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8")
                self.assertEqual(done.returncode, 0, done.stderr)
                shown = [re.sub("<.*?>", "", one) for one in re.findall(r'<p class="author">(.*?)</p>', json.loads(done.stdout)["html"])]
                self.assertEqual(shown, ["Ann Able", "Bob Baker", "Cy Plain"])

    @unittest.skipUnless(PANDOC, "needs Pandoc")
    def test_cli_live_title_uses_build_metadata_and_omits_a_titleless_block(self):
        launcher = [sys.executable, str(ROOT / "scripts" / "pdfmd")]
        sidecar = self.root / "report.yaml"
        sidecar.write_text("title: Sidecar title\nauthor: [First Author, Second Author]\ndate: Sidecar date\n", encoding="utf-8")
        text = "---\ntitle: Draft *title*\ndate: Draft date\n---\n\nBody text.\n"
        (self.root / "report.md").write_text(text, encoding="utf-8")
        built = subprocess.run(launcher + ["report.md", "-t", "html", "--standalone", "-o", "built.html"], cwd=self.root,
                               env={**os.environ}, capture_output=True, check=True, text=True, encoding="utf-8")
        self.assertEqual(built.returncode, 0)
        built_html = (self.root / "built.html").read_text(encoding="utf-8")
        for sample in ("Draft <em>title</em>", "First Author", "Second Author", "Draft date"):
            self.assertIn(sample, built_html)
        for draft, wanted, unwanted in (
            (text, ("Draft <em>title</em>", "First Author", "Second Author", "Draft date"), ("Sidecar title", "Sidecar date")),
            ("Body text.\n", ("Sidecar title", "First Author", "Sidecar date"), ("Draft date",)),
            ("---\ntitle: ''\n---\n\nBody text.\n", (), ("title-block-header", "First Author")),
        ):
            with self.subTest(draft=draft):
                done = subprocess.run(launcher + ["--api", "POST", "/api/render", json.dumps({"path": "report.md", "text": draft})],
                                      cwd=self.root, env={**os.environ}, capture_output=True, check=True, text=True, encoding="utf-8")
                preview = json.loads(done.stdout)
                html = preview["html"]
                self.assertEqual("title-block-header" in html, bool(wanted))
                for sample in wanted:
                    self.assertIn(sample, html)
                for sample in unwanted:
                    self.assertNotIn(sample, html)
                self.assertIn('data-pos="report.md@', html)
                self.assertFalse(any("requires a nonempty <title>" in warning for warning in preview["warnings"]), preview["warnings"])
        sidecar.unlink()
        done = subprocess.run(launcher + ["--api", "POST", "/api/render", json.dumps({"path": "report.md", "text": "# Promoted\n\n## Section\n"})],
                              cwd=self.root, env={**os.environ}, capture_output=True, check=True, text=True, encoding="utf-8")
        html = json.loads(done.stdout)["html"]
        self.assertIn('<h1 class="title">Promoted</h1>', html)
        self.assertIn('data-pos="report.md@3:1-4:1"', html)

    @unittest.skipUnless(PANDOC, "needs Pandoc")
    def test_live_excerpt_resolution_checks_the_project_before_reading(self):
        from pdfmd_excerpts.detach import preview_text
        from pdfmd_excerpts.resolution import read

        for name, key, page in (("../shared.json", "privatekey", "987"), ("excerpts.json", "a", "41")):
            (self.root / name).write_text(json.dumps({
                "pdfmd-excerpts": 1, "next-id": 2, "sources": {},
                "excerpts": [{"id": 1, "kind": "text", "key": key, "page": page, "parts": []}],
            }), encoding="utf-8")
        server = Core(self.root, filters=_pdfmd.serve_live_filters, places=lambda: [_pdfmd.cache_root()],
                      render_text=lambda source, metadata, text: preview_text(source, metadata, text, None))
        cases = [("../shared.json", False), ("excerpts.json", True)]
        if can_symlink():
            (self.root / "linked.json").symlink_to(self.root.parent / "shared.json")
            cases.append(("linked.json", False))

        for name, allowed in cases:
            with self.subTest(name=name), mock.patch("pdfmd_excerpts.resolution.read", wraps=read) as opened:
                text = f"---\npdfmd-options: {{excerpts: {name}}}\n---\n\nPassage [@x:1].\n"
                status, answer = server.handle("POST", "/api/render", {"path": "report.md", "text": text})
                self.assertEqual(status, 200, answer)
                self.assertEqual(opened.called, allowed, opened.call_args_list)
                self.assertNotIn("privatekey", answer["html"])
                self.assertEqual("41" in answer["html"], allowed)
                self.assertEqual(any("outside the project folder" in warning for warning in answer["warnings"]), not allowed)

    @unittest.skipUnless(PANDOC, "needs Pandoc")
    def test_the_live_view_keeps_the_tabs_of_a_block(self):
        from pdfmd_serve.commands import serve_core

        self.addCleanup(os.chdir, Path.cwd())
        server = serve_core(self.root)
        for block in ("::: tsv\nName\tNote\nwater\t18\n:::\n", "::: {.tsv}\n```\nName\tNote\nwater\t18\n```\n:::\n"):
            status, answer = server.handle("POST", "/api/render", {"path": "report.md", "text": block})
            self.assertEqual((status, answer["html"].count("<td"), answer["html"].count("<th")), (200, 2, 2 + answer["html"].count("<thead")), answer["html"])

    @unittest.skipUnless(PANDOC, "needs Pandoc")
    def test_the_live_view_reads_a_file_that_was_trusted_for_its_document(self):
        from pdfmd_config.linked import link_file, unlink_file
        from pdfmd_serve.commands import serve_core

        outside, text = self.root.parent / "outside.csv", '::: {.csv file="../outside.csv"}\n:::\n'
        outside.write_text("label,value\nOUTSIDEFIXTURE,12\n", encoding="utf-8")
        (self.root / "other.md").write_text("Other.\n", encoding="utf-8")
        self.addCleanup(os.chdir, Path.cwd())
        server = serve_core(self.root)

        def reads(name):
            status, answer = server.handle("POST", "/api/render", {"path": name, "text": text})
            self.assertEqual(status, 200, answer)
            read = "OUTSIDEFIXTURE" in answer["html"]
            self.assertEqual(any("outside the project folder" in line for line in answer["warnings"]), not read, answer["warnings"])
            self.assertNotIn(str(outside.parent), str(answer["warnings"]), "a page never learns where the file lies")
            return read

        self.assertFalse(reads("report.md"))
        link_file(self.root / "report.md", outside)
        self.addCleanup(unlink_file, outside.resolve())
        self.assertTrue(reads("report.md"))
        self.assertFalse(reads("other.md"), "another document of the folder")

    @unittest.skipUnless(PANDOC, "needs Pandoc")
    def test_live_bibliography_discovery_and_merge_skip_outside_files(self):
        from pdfmd_bibliography.sources import read_entries
        from pdfmd_excerpts.detach import preview_text

        secret = self.root.parent / "outside.bib"
        secret.write_text("@book{x:1, title={Private reference}}\n", encoding="utf-8")
        (self.root / "excerpts.json").write_text(json.dumps({
            "pdfmd-excerpts": 1, "next-id": 2, "sources": {},
            "excerpts": [{"id": 1, "kind": "text", "key": "a", "page": "41", "parts": []}],
        }), encoding="utf-8")
        server = Core(self.root, filters=_pdfmd.serve_live_filters, places=lambda: [_pdfmd.cache_root()],
                      render_text=lambda source, metadata, text: preview_text(source, metadata, text, None))
        cases = [("bibliography: ../outside.bib\n", True), ("bibliography: refs.bib\n", False)]
        if can_symlink():
            cases.extend((("bibliography: link.bib\n", True), ("", True)))
        for front, refused in cases:
            if front == "bibliography: link.bib\n":
                (self.root / "link.bib").symlink_to(secret)
            with self.subTest(front=front), mock.patch("pdfmd_bibliography.sources.read_entries", wraps=read_entries) as opened:
                text = f"---\ntitle: T\n{front}---\n\nPassage [@x:1].\n"
                status, answer = server.handle("POST", "/api/render", {"path": "report.md", "text": text})
                self.assertEqual(status, 200, answer)
                read = {call.args[0].resolve() for call in opened.call_args_list}
                self.assertNotIn(secret, read)
                self.assertIn(self.root / "refs.bib", read)
                self.assertIn("41", answer["html"])
                self.assertEqual(any("outside the project folder" in warning for warning in answer["warnings"]), refused)

    @unittest.skipUnless(PANDOC, "needs Pandoc")
    def test_live_folder_metadata_passes_only_project_bibliographies_to_pandoc(self):
        from pdfmd_serve import core as serve
        from pdfmd_serve.commands import serve_core

        outside = self.root.parent / "outside.bib"
        outside.write_text("@book{outside, title={Outside reference}}\n", encoding="utf-8")
        folder_meta = self.root / ".pdfmd" / "metadata.yaml"
        folder_meta.parent.mkdir()
        bibliography = ["refs.bib", outside.as_posix()]
        folder_meta.write_text(_pdfmd.yaml.safe_dump({"bibliography": bibliography}), encoding="utf-8")
        self.addCleanup(os.chdir, Path.cwd())
        server = serve_core(self.root)
        with mock.patch.object(serve, "pandoc_run", wraps=serve.pandoc_run) as render:
            status, answer = server.handle("POST", "/api/render", {"path": "report.md", "text": "Public body.\n"})
        self.assertEqual(status, 200, answer)
        self.assertIn("Public body.", answer["html"])
        self.assertTrue(any("outside the project folder" in warning for warning in answer["warnings"]))
        render.assert_called_once()
        argv = render.call_args.args[0]
        metadata = [Path(argv[index + 1]) for index, item in enumerate(argv) if item == "--metadata-file"]
        self.assertIn(folder_meta.resolve(), [path.resolve() for path in metadata])
        generated = [_pdfmd.yaml.safe_load(Path(item.partition("=")[2]).read_text(encoding="utf-8"))["pdfmd-merged"]
                     for item in argv if item.startswith("pdfmd-merged-file=")]
        self.assertEqual(len(generated), 1)
        self.assertEqual(len(generated[0]["bibliography"]), 1)
        self.assertEqual(generated[0]["bibliography"], [r"refs\.bib"])
        self.assertNotIn(outside.name, str(generated[0]))

    @unittest.skipUnless(PANDOC, "needs Pandoc")
    def test_project_images_are_resolved_relative_to_the_document(self):
        (self.root / "figs").mkdir()
        (self.root / "figs" / "bird plot.png").write_bytes(b"image bytes")
        text = '![plot](../figs/bird%20plot.png)\n\n![remote](https://example.org/a.png)\n'
        status, answer = self.core.handle("POST", "/api/render", {"path": "sub/n.md", "text": text})
        self.assertEqual(status, 200, answer)
        self.assertIn('/api/raw?path=figs%2Fbird+plot.png', answer["html"])
        self.assertIn('https://example.org/a.png', answer["html"])
        picture, _ = self.core.raw({"path": "figs/bird plot.png"})
        with picture.file:
            self.assertEqual(picture.file.read(), b"image bytes")
        status, answer = self.core.handle("POST", "/api/render", {"path": "sub/n.md", "text": '![plot](figs/bird%20plot.png)'})
        self.assertEqual(status, 200, answer)
        self.assertIn('/api/raw?path=figs%2Fbird+plot.png', answer["html"])

    @unittest.skipUnless(can_symlink(), "needs symbolic links")
    def test_preview_image_rewriting_respects_attributes_and_containment(self):
        outside = self.root.parent / "outside.png"
        outside.write_bytes(b"outside")
        (self.root / "escape.png").symlink_to(outside)
        markup = ('<img alt="src=\'decoy.png\'" src="figs/a.png?x=1&amp;y=2#part">'
                  '<img src="escape.png"><img src="../outside.png">'
                  '<script>const x = \"<img src=\"fake.png\">\";</script><!-- <img src="fake.png"> -->')
        result = self.core.preview_images(markup, self.root)
        self.assertIn('alt="src=\'decoy.png\'"', result)
        self.assertIn('src="/api/raw?x=1&amp;y=2&amp;path=figs%2Fa.png#part"', result)
        self.assertIn('src="escape.png"', result)
        self.assertIn('src="../outside.png"', result)
        self.assertEqual(result.count('fake.png'), 2)

    @unittest.skipUnless(PANDOC, "needs Pandoc")
    def test_cli_preview_keeps_unicode_separators_before_images(self):
        text = "Before\u2028after\n\n![bird](bird.png)\n"
        (self.root / "bird.png").write_bytes(b"picture")
        done = subprocess.run([sys.executable, str(ROOT / "scripts" / "pdfmd"), "--api", "POST", "/api/render",
                               json.dumps({"path": "report.md", "text": text})], cwd=self.root, env={**os.environ},
                              stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8", timeout=120)
        self.assertEqual(done.returncode, 0, done.stderr)
        markup = json.loads(done.stdout)["html"]
        self.assertIn("Before\u2028after</p>", markup)
        self.assertRegex(markup, r'<p[^>]*><img src="/api/raw\?path=bird.png"[^>]* alt="bird" /></p>')
        self.assertEqual(markup.count("<img "), 1)
        self.assertNotIn('src="bird.png"', markup)

    def test_without_pandoc_the_answer_says_so(self):
        core = Core(self.root, which=lambda name: None)
        status, answer = core.handle("POST", "/api/render", {"text": "# x"})
        self.assertEqual((status, answer["code"]), (503, "no_pandoc"))

    @unittest.skipUnless(PANDOC, "needs Pandoc")
    def test_render_gives_blocks_with_positions_and_no_word_wrappers(self):
        status, answer = self.core.handle("POST", "/api/render", {"path": "report.md", "text": "# Hi\n\nSee *this* and $x^2$.\n\n- a\n- b\n"})
        self.assertEqual(status, 200, answer)
        self.assertIn('<h1 data-pos="report.md@1:1-2:1"', answer["html"])
        # the form the page's source mirror reads (js/app.js blockLines): `name@line:col-line:col`
        import re
        self.assertTrue(all(re.search(r"@(\d+):\d+-(\d+):(\d+)$", position) for position in re.findall(r'data-pos="([^"]*)"', answer["html"])))
        _, nameless = self.core.handle("POST", "/api/render", {"text": "# Hi\n"})
        self.assertIn('data-pos="@1:1-2:1"', nameless["html"])
        self.assertIn("<em>this</em>", answer["html"])
        self.assertNotIn("data-wrapper", answer["html"])
        self.assertIn("<math", answer["html"])
        self.assertEqual(answer["warnings"], [])

    @unittest.skipUnless(PANDOC, "needs Pandoc")
    def test_a_row_and_a_list_item_have_their_own_place(self):
        """v3.35.125: a table had two positions in one attribute, which the page could not read; rows and items had none."""
        import re
        import pdfmd
        core = Core(self.root, filters=pdfmd.serve_live_filters)

        def places(text):
            status, answer = core.handle("POST", "/api/render", {"path": "report.md", "text": text})
            self.assertEqual(status, 200, answer)
            self.assertNotIn(";", "".join(re.findall(r'data-pos="([^"]*)"', answer["html"])))
            self.assertNotIn("data-items", answer["html"])
            self.assertNotIn("data-wrapper", answer["html"])
            found = {}
            for tag, first, last in re.findall(r'<(table|tr|li)\b[^>]*data-pos="report\.md@(\d+):\d+-(\d+):\d+"', answer["html"]):
                found.setdefault(tag, []).append((int(first), int(last)))
            return found

        self.assertEqual(places("| a | b |\n|---|---|\n| x | *y* z |\n|  | w |\n"), {"table": [(1, 5)], "tr": [(1, 2), (3, 4), (4, 5)]})
        # an item goes on to the end of what is nested in it; the lists in it and the numbered ones count too
        # (an old Pandoc, 3.1.3 for one, counts the empty lines after an item and all paragraphs of a loose one)
        self.assertIn(places("- one *two*\n  goes on\n- [ ] task\n  - deep\n- last\n\ntext\n\n1. loose\n\n   more\n\n2. too\n"),
                      ({"li": [(1, 3), (3, 5), (4, 5), (5, 6), (9, 10), (13, 14)]}, {"li": [(1, 3), (3, 5), (4, 5), (5, 7), (9, 13), (13, 15)]}))
        self.assertIn(places("- a\n\n  > - quoted\n\n- b\n"), ({"li": [(1, 2), (3, 4), (5, 6)]}, {"li": [(1, 5), (3, 4), (5, 7)]}))

    def test_places_are_left_out_when_the_items_are_not_the_same(self):
        from pdfmd_serve.core import one_position, place_items
        self.assertEqual(one_position("4:1-5:1;3:1-6:1"), "3:1-6:1")
        self.assertEqual(one_position("10:2-11:1;9:12-10:1"), "9:12-11:1")
        self.assertEqual(place_items('<ul data-pos="1:1-3:1" data-items="1:3-2:1,2:3-3:1"><li>a</li><li>b</li></ul><p>x</p>'),
                         '<ul data-pos="1:1-3:1"><li data-pos="1:3-2:1">a</li><li data-pos="2:3-3:1">b</li></ul><p>x</p>')
        for gone in ("<li>a</li>", "<li>a</li><li>b</li><li>c</li>", ""):          # a filter hid or added one
            self.assertEqual(place_items(f'<ul data-items="1:3-2:1,2:3-3:1">{gone}</ul>'), f"<ul>{gone}</ul>")
        self.assertEqual(place_items('<ol data-items="1:4-2:1,"><li>a</li><li></li></ol>'), '<ol><li data-pos="1:4-2:1">a</li><li></li></ol>')
        self.assertEqual(place_items("<ul><li>a</li></ul>"), "<ul><li>a</li></ul>")

    def test_the_word_wrappers_of_an_older_pandoc_go_too(self):
        """Pandoc 3.1.3 does not mark a wrapper (`data-wrapper="1"`): it is the span with a position and nothing else. A span of the
        author's own keeps its tag on both, and so does the block that carries the position."""
        from pdfmd_serve.core import strip_wrappers
        old = ('<div data-pos="3:1-4:1">\n<p><span data-pos="3:1-3:4">See</span><span data-pos="3:4-3:5"> </span><span data-pos="3:5-3:11">'
               '<em><span data-pos="3:6-3:10">this</span></em></span> <span class="x" data-pos="3:12-3:15">own</span></p>\n</div>')
        self.assertEqual(strip_wrappers(old), '<div data-pos="3:1-4:1">\n<p>See <em>this</em> <span class="x" data-pos="3:12-3:15">own</span></p>\n</div>')
        new = '<p data-pos="3:1-4:1"><span data-wrapper="1" data-pos="3:1-3:4">See</span> <span class="x" data-pos="3:5-3:8">own</span></p>'
        self.assertEqual(strip_wrappers(new), '<p data-pos="3:1-4:1">See <span class="x" data-pos="3:5-3:8">own</span></p>')

    @unittest.skipUnless(PANDOC, "needs Pandoc")
    def test_a_csv_block_is_a_table_when_the_core_is_given_pdfmds_filters(self):
        import pdfmd
        (self.root / "tables").mkdir()
        (self.root / "tables" / "t.csv").write_text("a,b\n1,2\n", encoding="utf-8")
        (self.root / "parts").mkdir()
        text = '::: {#tbl:t .csv file="tables/t.csv" caption="Cap"}\n:::\n'
        _, plain = Core(self.root).handle("POST", "/api/render", {"path": "parts/p.md", "text": text})
        self.assertNotIn("<table", plain["html"])                                 # the core alone is pandoc: no pdfmd syntax
        _, with_filter = Core(self.root, filters=pdfmd.serve_live_filters).handle("POST", "/api/render", {"path": "parts/p.md", "text": text})
        self.assertIn("<th>a</th>", with_filter["html"])                          # the file is found at the project's folder, from a part in parts/
        # `#tbl:t` is pandoc-crossref's: where it is installed, the live view numbers the caption as a build does
        caption = "Table 1: Cap" if shutil.which("pandoc-crossref") else "Cap"
        self.assertIn(f"<caption>{caption}</caption>", with_filter["html"])

    @unittest.skipUnless(PANDOC, "needs Pandoc")
    def test_cli_raw_latex_includes_obey_the_live_boundary(self):
        secret = self.root.parent / "outside.tex"
        secret.write_text("SECRET-OUTSIDE", encoding="utf-8")
        (self.root / "inside.tex").write_text("inside-value", encoding="utf-8")
        (self.root / "nested.tex").write_text(r"\input{../outside.tex}", encoding="utf-8")
        for command, name, expected in (("input", "../outside.tex", False), ("include", str(secret), False),
                                        ("input", "nested", False), ("input", "inside", True),
                                        ("input", r"\outside", False), ("input", " ../outside.tex ", False),
                                        ("input", " inside.tex ", True)):
            with self.subTest(command=command, name=name):
                source = "---\npdfmd-options: {raw: true}\n---\n\n```{=latex}\n" + "\\" + command + "{" + name + "}\n```\n"
                done = subprocess.run([sys.executable, str(ROOT / "scripts" / "pdfmd"), "--api", "POST", "/api/render",
                                       json.dumps({"path": "report.md", "text": source})], cwd=self.root, env={**os.environ},
                                      stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8", timeout=120)
                self.assertEqual(done.returncode, 0, done.stderr)
                answer = json.loads(done.stdout)
                if expected:
                    self.assertIn("inside-value", answer["html"])
                else:
                    self.assertNotIn("SECRET-OUTSIDE", answer["html"])
                    self.assertTrue(any("outside the project folder" in line for line in answer["warnings"]), answer)

    @unittest.skipUnless(PANDOC, "needs Pandoc")
    def test_fetch_checks_decoded_file_urls(self):
        outside = self.root.parent / "outside.txt"
        outside.write_text("SECRET-OUTSIDE", encoding="utf-8")
        inside = self.root / "inside.txt"
        inside.write_text("inside-value", encoding="utf-8")
        (self.root / "report.lua").write_text('''function Image(el)
  local ok, mime, data = pcall(pandoc.mediabag.fetch, el.src)
  return pandoc.Str(ok and data or "REFUSED")
end
''', encoding="utf-8")
        @contextlib.contextmanager
        def filters(document, metadata):
            yield ["--lua-filter", str(self.root / "report.lua")]
        core = Core(self.root, filters=filters)
        for url, allowed in ((outside.as_uri(), False), (inside.as_uri(), True),
                             (self.root.as_uri() + "/%2e%2e/outside.txt", False),
                             (outside.as_uri().replace("file:///", "file://localhost/"), False)):
            with self.subTest(url=url):
                text = f"![resource]({url})\n"
                (self.root / "report.md").write_text(text, encoding="utf-8")
                status, answer = core.handle("POST", "/api/render", {"path": "report.md", "text": text})
                self.assertEqual(status, 200, answer)
                if allowed:
                    self.assertIn("inside-value", answer["html"])
                else:
                    self.assertNotIn("SECRET-OUTSIDE", answer["html"])
                    self.assertTrue(any("outside the project folder" in line for line in answer["warnings"]), answer)

    @unittest.skipUnless(PANDOC and can_symlink(), "needs Pandoc and symlinks")
    def test_cli_trusted_cache_symlinks_are_checked_after_resolution(self):
        cache = self.root.parent / "cache" / "pdfmd"
        cache.mkdir(parents=True)
        outside = self.root.parent / "secret.csv"
        outside.write_text("k,v\nSECRET-OUTSIDE,1\n", encoding="utf-8")
        (cache / "safe.csv").write_text("k,v\ncache-value,2\n", encoding="utf-8")
        (cache / "escape.csv").symlink_to(outside)
        (cache / "safe-link.csv").symlink_to(cache / "safe.csv")
        env = {**os.environ, "XDG_CACHE_HOME": str(cache.parent), "LOCALAPPDATA": str(cache.parent)}
        for name, allowed in (("escape.csv", False), ("safe.csv", True), ("safe-link.csv", True)):
            with self.subTest(name=name):
                text = f'::: {{.csv file="{cache / name}"}}\n:::\n'
                done = subprocess.run([sys.executable, str(ROOT / "scripts" / "pdfmd"), "--api", "POST", "/api/render",
                                       json.dumps({"path": "report.md", "text": text})], cwd=self.root, env=env,
                                      stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8", timeout=120)
                self.assertEqual(done.returncode, 0, done.stderr)
                answer = json.loads(done.stdout)
                if allowed:
                    self.assertIn("cache-value", answer["html"])
                else:
                    self.assertNotIn("SECRET-OUTSIDE", answer["html"])
                    self.assertTrue(any("outside the project folder" in line for line in answer["warnings"]), answer)

    @unittest.skipUnless(PANDOC, "needs Pandoc")
    def test_cli_live_diagram_cache_uses_render_folder_outside_project(self):
        text = "---\npdfmd-options: {diagram-timeout: 0}\n---\n\n```dot\ndigraph { a -> b }\n```\n"
        for verbose in (False, True):
            with self.subTest(verbose=verbose):
                cache = self.root.parent / ("verbose-cache" if verbose else "quiet-cache")
                env = {**os.environ, "XDG_CACHE_HOME": str(cache), "LOCALAPPDATA": str(cache)}
                args = ["--verbose"] if verbose else []
                done = subprocess.run([sys.executable, str(ROOT / "scripts" / "pdfmd"), *args, "--api", "POST", "/api/render",
                                       json.dumps({"path": "report.md", "text": text})], cwd=self.root, env=env,
                                      stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8", timeout=120)
                self.assertEqual(done.returncode, 0, done.stderr)
                answer = json.loads(done.stdout)
                self.assertIn("digraph", answer["html"])
                self.assertFalse((cache / "pdfmd" / "raw" / "pictures").exists(), "a live render must not create the outside cache folder")
                notes = [line for line in answer["warnings"] if "diagram cache" in line and "per-render" in line]
                self.assertEqual(bool(notes), verbose, answer)

    @unittest.skipUnless(PANDOC, "needs Pandoc")
    def test_document_diagram_cache_is_project_local_or_temporary(self):
        probe = self.root / "probe.lua"
        probe.write_text('''function Pandoc(doc)
  local ok = pcall(pandoc.system.list_directory, os.getenv("TMPDIR") .. "/diagrams")
  return pandoc.Pandoc({pandoc.Para({pandoc.Str(ok and "temporary-cache" or "project-cache")})})
end
''', encoding="utf-8")
        for folder, temporary in ((self.root.parent / "outside-cache", True), (self.root / "local-cache", False)):
            @contextlib.contextmanager
            def filters(document, metadata):
                yield ["-V", 'pdfmd-diagram-config={"pdfmd-diagram-off":true}',
                       "-V", "pdfmd-raw-config=" + json.dumps({"pdfmd-raw-cache": str(folder)}),
                       "--lua-filter", str(ROOT / "lib/pdfmd_lua/diagram.lua"), "--lua-filter", str(probe)]
            core = Core(self.root, filters=filters)
            with self.subTest(folder=folder.name):
                status, answer = core.handle("POST", "/api/render", {"path": "report.md", "text": "```dot\nx\n```\n"})
                self.assertEqual(status, 200, answer)
                self.assertIn("temporary-cache" if temporary else "project-cache", answer["html"])
                self.assertEqual(folder.exists(), not temporary)

    @unittest.skipUnless(PANDOC, "needs Pandoc")
    def test_the_live_views_filters_open_nothing_outside_the_project(self):
        """Review finding G4.4: the text names the files a filter opens (`::: {.csv file=...}`). A name that leads out of the project, by
        `..`, by an absolute path or through a symlink, is refused with a warning; a file of the project is still a table."""
        import pdfmd
        secret = self.root.parent / "secret.csv"
        secret.write_text("k,v\nSECRET-OUTSIDE,1\n", encoding="utf-8")
        (self.root / "inside.csv").write_text("k,v\ninside-value,2\n", encoding="utf-8")
        core = Core(self.root, filters=pdfmd.serve_live_filters, places=lambda: [pdfmd.cache_root()])
        names = ["../secret.csv", secret.as_posix(), "sub/../../secret.csv"]
        if can_symlink():
            (self.root / "link.csv").symlink_to(secret)
            (self.root / "out").symlink_to(self.root.parent, target_is_directory=True)
            (self.root / "sub" / "up").symlink_to(self.root, target_is_directory=True)     # a link that stays inside, then `..` out
            names += ["link.csv", "out/secret.csv", "sub/up/../secret.csv"]
        for name in names:
            with self.subTest(name=name):
                status, answer = core.handle("POST", "/api/render", {"path": "report.md", "text": f'::: {{.csv file="{name}"}}\n:::\n'})
                self.assertEqual(status, 200, answer)
                self.assertNotIn("SECRET-OUTSIDE", answer["html"])
                refused = sum("ignored csv file" in line and "outside the project folder" in line for line in answer["warnings"])
                if sys.platform == "win32" and name == "sub/up/../secret.csv":
                    # Windows folds `up/..` lexically before it follows the link, so the file outside is never reached:
                    # no leak, and the warning says the file could not be opened instead.
                    refused += sum("could not open" in line for line in answer["warnings"])
                self.assertEqual(refused, 1, answer["warnings"])
        for document, name in (("sub/n.md", "../inside.csv"), ("report.md", (self.root / "inside.csv").as_posix())):
            with self.subTest(inside=name):
                status, answer = core.handle("POST", "/api/render", {"path": document, "text": f'::: {{.csv file="{name}"}}\n:::\n'})
                self.assertEqual(status, 200, answer)
                self.assertIn("inside-value", answer["html"])
                self.assertFalse(any("outside the project folder" in line for line in answer["warnings"]), answer["warnings"])

    @unittest.skipUnless(PANDOC, "needs Pandoc")
    def test_the_live_view_shows_pdfmds_syntax_as_a_build_does(self):
        """Calc (an inline `{=}` and a `::: calc` div: both need the document as the reader gives it, which `sourcepos` changes), callouts and
        page breaks come from the one list every build uses, and what is not saved yet is read from the text, not from the file."""
        import pdfmd
        core = Core(self.root, filters=pdfmd.serve_live_filters)
        (self.root / "parts").mkdir()
        saved = "A half is `1/2`{=}.\n\n::: calc\nV = 7 - 2 = {ans} mL\n:::\n"
        (self.root / "parts" / "p.md").write_text(saved, encoding="utf-8")
        for text in (saved, saved + "\n> [!NOTE]\n> Careful.\n\n<!-- pagebreak -->\n"):          # the second is not on disk
            with self.subTest(unsaved=text != saved):
                status, answer = core.handle("POST", "/api/render", {"path": "parts/p.md", "text": text})
                self.assertEqual(status, 200, answer)
                self.assertIn("A half is 0.5.", answer["html"])
                self.assertIn("V = 7 - 2 = 5 mL", answer["html"])
                self.assertNotIn("{ans}", answer["html"])
                self.assertNotIn("data-wrapper", answer["html"])
        self.assertIn('class="callout', answer["html"])
        self.assertIn("page-break-after", answer["html"])
        self.assertEqual(sorted(p.name for p in (self.root / "parts").iterdir()), ["p.md"], "no copy of the text is left in the folder")

    def test_every_build_and_the_live_view_take_the_filters_from_one_list(self):
        """Entry 3do: a syntax of pdfmd's own is added to document_filter_args() once and shows in every writer and in the live view. A
        build site that writes the filters out itself again would be the second list this guards against."""
        import ast
        from source_support import python_sources

        def called(call: ast.Call) -> str:
            # `x(...)` in pdfmd.py, `core.x(...)` in a package that was handed the pdfmd module (entry 3fi: the split)
            if isinstance(call.func, ast.Name):
                return call.func.id
            if isinstance(call.func, ast.Attribute) and isinstance(call.func.value, ast.Name) and call.func.value.id == "core":
                return call.func.attr
            return ""

        trees = [ast.parse(path.read_text(encoding="utf-8")) for path in python_sources()]
        helpers = {"metadata_append_args", "md_macro_args", "csv_table_filter_args", "pagebreak_filter_args", "indent_filter_args",
                   "markup_filter_args", "table_caption_args", "linebreak_args", "title_filter_args", "cover_filter_args",
                   "raw_filter_args", "crossref_filter_args"}
        # pdfmd.py and lib/: report mode (lib/pdfmd_report) wrote the list out itself until 3.32.53, out of this test's sight
        callers: dict[str, set] = {name: set() for name in helpers}
        for tree in trees:
            for function in ast.walk(tree):
                if isinstance(function, ast.FunctionDef):
                    for call in ast.walk(function):
                        if isinstance(call, ast.Call) and called(call) in callers:
                            callers[called(call)].add(function.name)
        self.assertEqual({name: sorted(where) for name, where in callers.items()},
                         {name: ["document_filter_args"] for name in helpers})
        live = [node for tree in trees for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == "serve_live_filters"]
        self.assertEqual(len(live), 1, "serve_live_filters is defined once, in pdfmd.py or a package")
        self.assertIn("document_filter_args", {called(call) for call in ast.walk(live[0]) if isinstance(call, ast.Call)})

    @unittest.skipUnless(PANDOC, "needs Pandoc")
    def test_render_of_what_is_not_written_yet(self):
        status, answer = self.core.handle("POST", "/api/render", {"text": "**unclosed"})
        self.assertEqual(status, 200)
        self.assertIn("**unclosed", answer["html"])


class PageFixtures(unittest.TestCase):
    def test_the_fixtures_name_the_endpoints_the_api_has(self):
        """The page's api.js calls these; each is a route of the core (a rename on one side fails here)."""
        from pdfmd_serve.core import ROUTES
        source = (WEB / "js" / "api.js").read_text(encoding="utf-8")
        for method, path in ROUTES:
            self.assertIn(path.split("?")[0], source, f"{method} {path} is not called by js/api.js")

    def test_the_page_is_all_there(self):
        for name in ("index.html", "css/app.css", "js/api.js", "js/app.js", "js/editor.js", "js/native.js", "fixtures/fixtures.js", "vendor/cm/codemirror.js", "js/marks.js", "js/pdfview.js",
                     "vendor/pdfjs/pdf.js", "vendor/pdfjs/pdf.worker.js", "vendor/pdfjs/openjpeg_nowasm_fallback.js", "vendor/pdfjs/LICENSES.txt", "__init__.py"):
            self.assertTrue((WEB / name).is_file(), name)


class UnreadRefusals(unittest.TestCase):
    """Exercise the refusal and cleanup without binding a socket (also runs in the sandbox)."""

    def handler(self, length="100000", limit=64):
        from pdfmd_serve.shell import Handler
        handler = Handler.__new__(Handler)
        handler.headers = {"Content-Length": length, "Host": "localhost:1234", "Authorization": "Bearer tok-123"}
        handler.server = SimpleNamespace(max_body=limit, token="tok-123", hosts={"localhost:1234"}, server_address=("127.0.0.1", 1234))
        handler.command = "PUT"
        handler.path = "/api/file"
        handler.connection = mock.Mock()
        handler.rfile = mock.Mock()
        handler.rfile.read1.return_value = b""
        handler.wfile = mock.Mock()
        handler.refuse = mock.Mock()
        return handler

    def test_unread_refusals_send_then_half_close_before_discarding(self):
        import socket
        for length, limit, status in (("100000", 64, 413), ("100000", 0, 403), ("-1", 64, 400), ("invalid", 64, 400)):
            with self.subTest(length=length, limit=limit):
                handler = self.handler(length, limit)
                events = mock.Mock()
                for name in ("refuse", "wfile", "connection", "rfile"):
                    events.attach_mock(getattr(handler, name), name)
                handler.handle_any()
                self.assertEqual(handler.refuse.call_args.args[0], status)
                self.assertTrue(handler.close_connection)
                handler.rfile.read.assert_not_called()
                handler.connection.shutdown.assert_called_once_with(socket.SHUT_WR)
                calls = events.mock_calls
                self.assertEqual(calls[0][0], "refuse", "the response precedes all transport cleanup")
                self.assertLess(calls.index(mock.call.wfile.flush()), calls.index(mock.call.connection.shutdown(socket.SHUT_WR)))
                self.assertLess(calls.index(mock.call.connection.shutdown(socket.SHUT_WR)),
                                next(i for i, call in enumerate(calls) if call[0] == "rfile.read1"))

    def test_discard_has_a_byte_budget_even_when_the_peer_keeps_sending(self):
        from pdfmd_serve.shell import MAX_REQUEST_MB
        handler = self.handler()
        discarded = 0

        def read(size):
            nonlocal discarded
            discarded += size
            self.assertLessEqual(discarded, MAX_REQUEST_MB * 1024 * 1024)
            return b"x" * size

        handler.rfile.read1.side_effect = read
        with mock.patch("time.monotonic", return_value=0):
            handler.handle_any()
        self.assertEqual(discarded, MAX_REQUEST_MB * 1024 * 1024)

    def test_discard_has_an_absolute_deadline_even_when_the_peer_trickles(self):
        handler = self.handler()
        handler.rfile.read1.return_value = b"x"
        with mock.patch("time.monotonic", side_effect=(0, 0, 0.75, 2)):
            handler.handle_any()
        self.assertEqual(handler.rfile.read1.call_count, 2)
        waits = [call.args[0] for call in handler.connection.settimeout.call_args_list]
        self.assertEqual(len(waits), 2)
        self.assertGreater(waits[0], waits[1], "each read gets only the time left, not a fresh timeout")

    def test_a_stalled_or_disconnected_peer_does_not_escape_cleanup(self):
        for error in (TimeoutError, ConnectionResetError, ConnectionAbortedError, BrokenPipeError):
            with self.subTest(error=error):
                handler = self.handler()
                handler.rfile.read1.side_effect = error
                handler.handle_any()
                handler.rfile.read1.assert_called_once()

    def test_an_interrupted_body_read_also_half_closes(self):
        import socket
        handler = self.handler(length="32")
        handler.rfile.read.side_effect = ConnectionResetError
        handler.handle_any()
        self.assertEqual(handler.refuse.call_args.args[0], 400)
        handler.connection.shutdown.assert_called_once_with(socket.SHUT_WR)

    def test_a_body_with_no_token_or_a_wrong_token_is_refused_before_reading(self):
        for token in ("", "Bearer wrong"):
            with self.subTest(token=token):
                handler = self.handler(length="32")
                handler.headers["Authorization"] = token
                handler.send = mock.Mock()
                handler.handle_any()
                handler.rfile.read.assert_not_called()
                handler.refuse.assert_called_once()
                self.assertEqual(handler.refuse.call_args.args[0], 403)
                self.assertTrue(handler.close_connection)

    def test_unparseable_request_components_are_refused_before_processing_the_body(self):
        for origin, status, code in ((None, 400, "request-target"), ("http://localhost:1234", 403, "origin")):
            with self.subTest(origin=origin):
                handler = self.handler(length="32")
                if origin:
                    handler.headers["Origin"] = origin
                with mock.patch("pdfmd_serve.shell.urlsplit", side_effect=ValueError("invalid URL")):
                    handler.handle_any()
                self.assertEqual(handler.refuse.call_args.args[:2], (status, code))
                handler.rfile.read.assert_not_called()
                self.assertTrue(handler.close_connection)

    def test_unclosed_ipv6_origin_is_refused_before_reading_the_body(self):
        handler = self.handler(length="32")
        handler.headers["Origin"] = "http://[::1"
        handler.handle_any()
        self.assertEqual(handler.refuse.call_args.args[:2], (403, "origin"))
        handler.rfile.read.assert_not_called()
        self.assertTrue(handler.close_connection)

    def test_a_cookie_for_each_port_can_coexist(self):
        cookies = []
        for port, token in ((1234, "tok-123"), (5678, "tok-456")):
            handler = self.handler(length="0")
            handler.server.server_address = ("127.0.0.1", port)
            handler.server.hosts = {f"localhost:{port}"}
            handler.server.token = token
            handler.headers["Host"] = f"localhost:{port}"
            handler.command = "GET"
            handler.path = f"/?t={token}"
            handler.send = mock.Mock()
            handler.handle_any()
            cookies.append(handler.send.call_args.args[3]["Set-Cookie"].split(";")[0])
        self.assertNotEqual(cookies[0].split("=")[0], cookies[1].split("=")[0])
        handler.headers = {"Cookie": "; ".join(cookies)}
        self.assertTrue(handler.authorised())
        handler.server.server_address = ("127.0.0.1", 1234)
        handler.server.token = "tok-123"
        self.assertTrue(handler.authorised())

    def test_the_client_still_requires_a_response_after_each_os_send_error(self):
        response = b"HTTP/1.1 413 Request Entity Too Large\r\n\r\n"
        for error in (ConnectionResetError, ConnectionAbortedError, BrokenPipeError):
            with self.subTest(error=error), mock.patch("socket.create_connection") as connect:
                sock = connect.return_value.__enter__.return_value
                sock.sendall.side_effect = error
                sock.recv.side_effect = (response, b"")
                self.assertEqual(Http.raw_request(1234, "request"), response)

    def test_the_client_keeps_a_response_before_each_os_receive_error(self):
        response = b"HTTP/1.1 413 Request Entity Too Large\r\n\r\n"
        for error in (ConnectionResetError, ConnectionAbortedError, BrokenPipeError):
            with self.subTest(error=error), mock.patch("socket.create_connection") as connect:
                sock = connect.return_value.__enter__.return_value
                sock.recv.side_effect = (response, error)
                self.assertEqual(Http.raw_request(1234, "request"), response)


class Start(Folder):
    def test_the_start_asks_nobody_for_the_computer_s_name(self):
        with mock.patch("socket.getfqdn", side_effect=AssertionError("a name lookup, which may take half a minute")), \
                mock.patch("socket.gethostbyaddr", side_effect=AssertionError("a name lookup")):
            server = Server(self.core, WEB, "tok-123")
        self.addCleanup(server.server_close)
        self.assertEqual((server.server_name, server.server_port), ("127.0.0.1", server.server_address[1]))


class Http(Folder):
    def setUp(self):
        super().setUp()
        self.server = Server(self.core, WEB, "tok-123")
        self.thread = threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
        self.thread.start()
        self.addCleanup(self.stop)
        self.port = self.server.server_address[1]

    def stop(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(5)

    def ask(self, method, path, body=None, headers=None, host=None):
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        headers = dict(headers or {})
        headers.setdefault("Host", host or f"127.0.0.1:{self.port}")
        try:
            connection.request(method, path, body=body, headers=headers)
            response = connection.getresponse()
            return response.status, dict(response.getheaders()), response.read()
        finally:
            connection.close()

    def bearer(self):
        return {"Authorization": "Bearer tok-123"}

    @staticmethod
    def raw_request(port, head: str) -> bytes:
        """Send the supplied request, then collect the answer across packets, including after a refused upload interrupts sending.
        A header-only refusal must answer without waiting for the body; a server that waits for it times out here."""
        import socket
        answer = b""
        with socket.create_connection(("127.0.0.1", port), timeout=10) as sock:
            try:
                sock.sendall(head.encode("ascii"))
            except (ConnectionResetError, ConnectionAbortedError, BrokenPipeError):
                pass        # a refused upload can fail while sending; still require the response below
            while True:
                try:
                    chunk = sock.recv(65536)
                except (socket.timeout, ConnectionResetError, ConnectionAbortedError, BrokenPipeError):
                    break
                if not chunk:
                    break
                answer += chunk
        return answer

    def test_a_body_over_the_limit_or_a_negative_length_is_refused_unread(self):
        server = Server(self.core, WEB, "tok-123", max_body=64)
        thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
        thread.start()
        self.addCleanup(lambda: (server.shutdown(), server.server_close(), thread.join(5)))
        port = server.server_address[1]
        huge = self.raw_request(port, f"PUT /api/file HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\nContent-Length: {10 ** 12}\r\n\r\n")
        self.assertIn(b" 413 ", huge.split(b"\r\n")[0], "answered at once, without waiting for (or allocating) the body")
        self.assertIn(b"serve-max-request-mb", huge)
        negative = self.raw_request(port, f"PUT /api/file HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\nContent-Length: -1\r\n\r\n")
        self.assertIn(b" 400 ", negative.split(b"\r\n")[0], "read(-1) would wait for the end of the connection")
        connection = http.client.HTTPConnection("127.0.0.1", port, timeout=10)     # a body within the limit still goes through
        connection.request("POST", "/api/file", body=json.dumps({"path": "small.md", "text": "x"}),
                           headers={"Authorization": "Bearer tok-123", "Host": f"127.0.0.1:{port}"})
        self.assertEqual(answer_status(connection), 201)
        connection.close()

    def _serve_with(self, max_body):
        server = Server(self.core, WEB, "tok-123", max_body=max_body)
        thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
        thread.start()
        self.addCleanup(lambda: (server.shutdown(), server.server_close(), thread.join(5)))
        return server.server_address[1]

    def _post_file(self, port, text="x"):
        body = json.dumps({"path": "new.md", "text": text})
        return self.raw_request(port, f"POST /api/file HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\nAuthorization: Bearer tok-123\r\n"
                                      f"Content-Type: application/json\r\nContent-Length: {len(body)}\r\n\r\n{body}")

    def test_a_request_limit_of_zero_switches_bodies_off_and_reading_still_works(self):
        port = self._serve_with(0)
        answer = self._post_file(port)
        self.assertIn(b" 403 ", answer.split(b"\r\n")[0])
        self.assertIn(b"serve-max-request-mb", answer)
        self.assertIn(b"switches bodies off", answer)
        self.assertIn(b"bodies_off", answer)
        self.assertFalse((self.root / "new.md").exists(), "nothing was written")
        connection = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
        connection.request("GET", "/api/project", headers={"Authorization": "Bearer tok-123"})
        self.assertEqual(answer_status(connection), 200)
        connection.close()

    def test_a_negative_request_limit_is_no_limit_and_a_positive_one_is_the_cap(self):
        unbound = self._serve_with(None)        # what a negative number becomes
        self.assertIn(b" 201 ", self._post_file(unbound, "x" * 100000).split(b"\r\n")[0])
        capped = self._serve_with(64)
        self.assertIn(b" 413 ", self._post_file(capped, "x" * 100000).split(b"\r\n")[0])

    def test_large_unread_bodies_deliver_the_refusal(self):
        body = "x" * (4 * 1024 * 1024)        # larger than the TCP socket buffers, not just a header-only refusal
        for limit, length, status, code in ((64, str(len(body)), 413, "too_large"),
                                          (0, str(len(body)), 403, "bodies_off"),
                                          (64, "-1", 400, "length"), (64, "invalid", 400, "length")):
            port = self._serve_with(limit)
            for attempt in range(3):
                with self.subTest(limit=limit, length=length, attempt=attempt):
                    answer = self.raw_request(port, f"POST /api/file HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\n"
                                                   f"Content-Length: {length}\r\n\r\n{body}")
                    self.assertIn(f" {status} ".encode(), answer.split(b"\r\n")[0])
                    self.assertEqual(json.loads(answer.split(b"\r\n\r\n", 1)[1])["code"], code)
        self.assertFalse((self.root / "new.md").exists())

    def test_the_setup_value_of_the_request_limit_zero_negative_positive(self):
        # 0.000000001 MB is under one byte: a cap of one byte (413), never 0, which would switch bodies off (403)
        for value, small, big in ((0, 403, 403), (-1, 201, 201), (0.001, 201, 413), ("0.000000001", 413, 413)):
            config = self.root / f"config{value}.yaml"
            config.write_text(f"options:\n  serve-max-request-mb: {value}\n", encoding="utf-8")
            process = subprocess.Popen([sys.executable, str(ROOT / "scripts" / "pdfmd"), "--serve"], cwd=self.root, stdout=subprocess.PIPE,
                                       stderr=subprocess.PIPE, stdin=subprocess.DEVNULL, text=True, encoding="utf-8",
                                       env={**os.environ, "PDFMD_CONFIG": str(config)})
            try:
                info = json.loads(process.stdout.readline())
                for text, status in (("x", small), ("x" * 4000, big)):
                    connection = http.client.HTTPConnection("127.0.0.1", info["port"], timeout=30)
                    connection.request("POST", "/api/file", body=json.dumps({"path": f"n{value}-{len(text)}.md", "text": text}),
                                       headers={"Authorization": "Bearer " + info["token"], "Content-Type": "application/json"})
                    self.assertEqual(answer_status(connection), status, f"limit {value}, {len(text)} characters")
                    connection.close()
            finally:
                process.terminate()
                process.communicate(timeout=30)

    @unittest.skipUnless(os.name == "posix", "a watched process is seen on POSIX only")
    def test_the_server_watches_only_the_process_it_is_told_about(self):
        import io
        from contextlib import redirect_stderr
        from unittest import mock
        from pdfmd_serve.shell import ParentGone
        clean = {key: value for key, value in os.environ.items() if key != "PDFMD_SERVE_PARENT"}
        with mock.patch.dict(os.environ, clean, clear=True):
            server = Server(self.core, WEB, "tok-123")
            self.addCleanup(server.server_close)
            self.assertIsNone(server.parent, "no variable: nothing is watched")
            server.service_actions()
        with mock.patch.dict(os.environ, {"PDFMD_SERVE_PARENT": str(os.getpid())}):
            watched = Server(self.core, WEB, "tok-123")
            self.addCleanup(watched.server_close)
            self.assertEqual(watched.parent, os.getpid())
            watched.service_actions()                                  # it exists: nothing happens
            watched.parent = 2 ** 22 + 12345                           # a process that is not there
            with self.assertRaises(ParentGone):
                watched.service_actions()
        for bad in ("abc", "0", "-5", "1.5"):
            with mock.patch.dict(os.environ, {"PDFMD_SERVE_PARENT": bad}), redirect_stderr(io.StringIO()) as err:
                server = Server(self.core, WEB, "tok-123")
                self.addCleanup(server.server_close)
                self.assertIsNone(server.parent, bad)
                self.assertEqual(err.getvalue().count("WARN"), 1, bad)

    def test_it_listens_on_the_loopback_only(self):
        self.assertEqual(self.server.server_address[0], "127.0.0.1")

    def test_no_token_no_answer(self):
        self.assertEqual(self.ask("GET", "/")[0], 403)
        self.assertEqual(self.ask("GET", "/api/project")[0], 403)
        self.assertEqual(self.ask("GET", "/api/project", headers={"Authorization": "Bearer wrong"})[0], 403)
        self.assertEqual(self.ask("GET", "/?t=wrong")[0], 403)

    def test_the_printed_url_trades_the_token_for_a_cookie(self):
        status, headers, _ = self.ask("GET", "/?t=tok-123")
        self.assertEqual((status, headers["Location"]), (302, "/"))
        cookie = headers["Set-Cookie"]
        self.assertIn("HttpOnly", cookie)
        self.assertIn("SameSite=Strict", cookie)
        status, _, page = self.ask("GET", "/", headers={"Cookie": cookie.split(";")[0]})
        self.assertEqual(status, 200)
        self.assertIn(b"<title>", page)

    def test_the_page_is_served_with_the_right_types_and_a_policy(self):
        status, headers, _ = self.ask("GET", "/js/app.js", headers=self.bearer())
        self.assertEqual(status, 200)
        self.assertTrue(headers["Content-Type"].startswith("text/javascript"))
        self.assertIn("script-src 'self'", headers["Content-Security-Policy"])
        self.assertNotIn("Access-Control-Allow-Origin", headers)
        self.assertEqual(self.ask("GET", "/demo/report.md", headers=self.bearer())[0], 404, "the maintainer's demo is not the page")
        self.assertEqual(self.ask("GET", "/../pdfmd.py", headers=self.bearer())[0], 404)
        self.assertEqual(self.ask("GET", "/%2e%2e/%2e%2e/pdfmd.py", headers=self.bearer())[0], 404)

    def test_another_host_name_is_refused(self):
        self.assertEqual(self.ask("GET", "/api/project", headers=self.bearer(), host="evil.example:80")[0], 403)
        self.assertEqual(self.ask("GET", "/api/project", headers=self.bearer(), host=f"localhost:{self.port}")[0], 200)

    def test_a_write_from_another_origin_is_refused(self):
        body = json.dumps({"path": "n.md", "text": "x"})
        status, _, _ = self.ask("POST", "/api/file", body, {**self.bearer(), "Origin": "http://evil.example", "Content-Length": str(len(body))})
        self.assertEqual(status, 403)
        self.assertFalse((self.root / "n.md").exists())
        status, _, _ = self.ask("POST", "/api/file", body, {**self.bearer(), "Origin": f"http://127.0.0.1:{self.port}", "Content-Length": str(len(body))})
        self.assertEqual(status, 201)

    def test_raw_serves_a_picture_and_a_pdf_as_they_are(self):
        (self.root / "sub" / "p.png").write_bytes(b"\x89PNG\r\n\x1a\nfake")
        (self.root / "sub" / "b.pdf").write_bytes(b"%PDF-1.4 fake")
        status, headers, body = self.ask("GET", "/api/raw?path=sub/p.png", headers=self.bearer())
        self.assertEqual((status, headers["Content-Type"], body), (200, "image/png", b"\x89PNG\r\n\x1a\nfake"))
        status, headers, body = self.ask("GET", "/api/raw?path=sub/b.pdf", headers=self.bearer())
        self.assertEqual((status, headers["Content-Type"], body), (200, "application/pdf", b"%PDF-1.4 fake"))
        for path, code, why in (("report.md", 415, "not_viewable"), ("sub/none.png", 404, "no_file"), ("../x.png", 403, "outside")):
            status, _, body = self.ask("GET", "/api/raw?path=" + path, headers=self.bearer())
            self.assertEqual((status, json.loads(body)["code"]), (code, why), path)
        status, _, _ = self.ask("GET", "/api/raw?path=sub/p.png")
        self.assertEqual(status, 403)                                            # no token, no picture

    def test_raw_sends_a_large_file_in_pieces_and_never_reads_it_whole(self):
        data = os.urandom(1024) * 3000 + b"end"                                  # many pieces and a rest
        (self.root / "big.pdf").write_bytes(data)
        (self.root / "empty.png").write_bytes(b"")
        with mock.patch.object(Path, "read_bytes", side_effect=AssertionError("read whole")):
            status, headers, body = self.ask("GET", "/api/raw?path=big.pdf", headers=self.bearer())
            self.assertEqual((status, headers["Content-Length"], body == data), (200, str(len(data)), True))
            self.assertNotIn("Accept-Ranges", headers)
            status, headers, body = self.ask("GET", "/api/raw?path=big.pdf", headers={**self.bearer(), "Range": "bytes=0-9"})
            self.assertEqual((status, len(body)), (200, len(data)), "this route has no ranges")
            status, headers, body = self.ask("HEAD", "/api/raw?path=big.pdf", headers=self.bearer())
            self.assertEqual((status, headers["Content-Length"], body), (200, str(len(data)), b""))
            status, headers, body = self.ask("GET", "/api/raw?path=empty.png", headers=self.bearer())
            self.assertEqual((status, headers["Content-Length"], body), (200, "0", b""))

    def test_a_file_that_becomes_shorter_while_it_is_sent_ends_the_answer(self):
        from pdfmd_serve.stream import PIECE_BYTES, FilePart

        path = self.root / "big.pdf"
        send = FilePart.write_to

        def shorten(part, destination):
            os.truncate(path, PIECE_BYTES)
            return send(part, destination)

        class Broken(io.BytesIO):
            def read(self, size=-1):
                raise OSError("the disk went away")

        def unreadable(part, destination):
            part.file.close()
            part.file = Broken()
            return send(part, destination)

        for fault, arrived in ((shorten, PIECE_BYTES), (unreadable, 0)):
            path.write_bytes(b"x" * (3 * PIECE_BYTES))
            with self.subTest(fault=fault.__name__), mock.patch.object(FilePart, "write_to", fault):
                with self.assertRaises(http.client.IncompleteRead) as error:     # and not a wait for the rest
                    self.ask("GET", "/api/raw?path=big.pdf", headers=self.bearer())
                self.assertEqual(len(error.exception.partial), arrived)
        self.assertEqual(self.ask("GET", "/api/project", headers=self.bearer())[0], 200, "the server goes on")

    @unittest.skipUnless(os.name == "posix", "Windows does not delete an open file")
    def test_a_file_deleted_while_it_is_sent_still_arrives_whole(self):
        from pdfmd_serve.stream import FilePart

        path = self.root / "gone.png"
        path.write_bytes(b"y" * 200000)
        send = FilePart.write_to

        def delete(part, destination):
            path.unlink()
            return send(part, destination)

        with mock.patch.object(FilePart, "write_to", delete):
            self.assertEqual(self.ask("GET", "/api/raw?path=gone.png", headers=self.bearer())[2], b"y" * 200000)

    def test_a_page_that_leaves_while_a_picture_is_sent_is_no_error(self):
        from pdfmd_serve.stream import FilePart

        (self.root / "p.png").write_bytes(b"z" * 1000)
        with mock.patch.object(FilePart, "write_to", side_effect=BrokenPipeError), \
                mock.patch.object(self.server, "handle_error") as complaint:
            with self.assertRaises(http.client.IncompleteRead):
                self.ask("GET", "/api/raw?path=p.png", headers=self.bearer())
        complaint.assert_not_called()
        self.assertEqual(self.ask("GET", "/api/raw?path=p.png", headers=self.bearer())[2], b"z" * 1000)

    def test_the_api_over_http(self):
        status, _, body = self.ask("GET", "/api/project", headers=self.bearer())
        self.assertEqual((status, json.loads(body)["main"]), (200, "report.md"))
        status, _, body = self.ask("GET", "/api/file?path=../x", headers=self.bearer())
        self.assertEqual((status, json.loads(body)["code"]), (403, "outside"))

    def test_excerpt_source_verifies_the_token_magic_and_range(self):
        contents = b"%PDF-1.4 synthetic"
        (self.root / "signed.data").write_bytes(contents)
        (self.root / "unsigned.pdf").write_bytes(b"not a PDF")
        (self.root / "excerpts.json").write_text(json.dumps({
            "pdfmd-excerpts": 1, "next-id": 1, "excerpts": [],
            "sources": {"good": {"file": "signed.data"}, "bad": {"file": "unsigned.pdf"}},
        }), encoding="utf-8")
        target = "/api/source?" + urlencode({"key": "good"})
        self.assertEqual(self.ask("GET", target)[0], 403)
        self.assertEqual(self.ask("POST", "/api/excerpts", body='{"key":"good"}')[0], 403)
        self.assertEqual(self.ask("GET", target, headers=self.bearer())[2], contents)
        for value, start, end in (("bytes=1-4", 1, 4), ("bytes=7-", 7, len(contents) - 1),
                                  ("bytes=-3", len(contents) - 3, len(contents) - 1)):
            status, headers, payload = self.ask("GET", target, headers={**self.bearer(), "Range": value})
            self.assertEqual((status, headers["Content-Type"], headers["Accept-Ranges"]), (206, "application/pdf", "bytes"))
            self.assertEqual(headers["Content-Range"], f"bytes {start}-{end}/{len(contents)}")
            self.assertEqual(payload, contents[start:end + 1])
        status, headers, payload = self.ask("HEAD", target, headers=self.bearer())
        self.assertEqual((status, headers["Content-Length"], payload), (200, str(len(contents)), b""))
        status, headers, _ = self.ask("GET", target, headers={**self.bearer(), "Range": "bytes=100-"})
        self.assertEqual((status, headers["Content-Range"]), (416, f"bytes */{len(contents)}"))
        self.assertEqual(self.ask("GET", "/api/source?key=bad", headers=self.bearer())[0], 415)
        self.assertEqual(self.ask("GET", "/api/source?key=signed.data", headers=self.bearer())[0], 404)


class CommandLine(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.folder = Path(self.tmp.name).resolve()
        (self.folder / "a.md").write_text("# A\n\ntext\n", encoding="utf-8")

    def pdfmd(self, *args, env=None, input=None):
        return subprocess.run([sys.executable, str(ROOT / "pdfmd.py"), *args], cwd=self.folder, capture_output=True, text=True, timeout=120,
                              env=env, input=input, encoding="utf-8")

    def test_api_answers_on_stdout(self):
        done = self.pdfmd("--api", "GET", "/api/project")
        self.assertEqual(done.returncode, 0, done.stderr)
        project = json.loads(done.stdout)
        self.assertEqual((project["main"], project["api"]), ("a.md", API_VERSION))
        self.assertEqual(project["name"], self.folder.name)

    def test_api_exit_code_and_stdin(self):
        self.assertEqual(self.pdfmd("--api", "GET", "/api/file?path=../x").returncode, 1)
        done = self.pdfmd("--api", "POST", "/api/file", "-", input='{"path": "b.md", "text": "# B\\n"}')
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual((self.folder / "b.md").read_text(encoding="utf-8"), "# B\n")
        self.assertEqual(self.pdfmd("--api", "GET").returncode, 2)
        self.assertEqual(self.pdfmd("--api", "FETCH", "/api/project").returncode, 2)

    def test_render_without_pandoc_on_an_empty_path(self):
        # An empty PATH is not enough on Windows: pdfmd also looks in %ProgramFiles%\Pandoc, where the CI runner installs it.
        with tempfile.TemporaryDirectory() as nothing:      # an empty folder of its own, outside the served project
            env = {**os.environ, "PATH": "", **hidden_tools(nothing)}
            done = self.pdfmd("--api", "POST", "/api/render", '{"text": "# x"}', env=env)
        self.assertEqual(done.returncode, 1, done.stderr)
        self.assertEqual(json.loads(done.stdout)["code"], "no_pandoc")

    def test_serve_prints_one_json_line_and_builds_nothing(self):
        (self.folder / "z.md").write_text("# Z\n", encoding="utf-8")        # two documents: bare pdfmd would pick one and build it
        process = subprocess.Popen([sys.executable, str(ROOT / "pdfmd.py"), "--serve"], cwd=self.folder, stdout=subprocess.PIPE,
                                   stderr=subprocess.PIPE, text=True, encoding="utf-8")
        try:
            info = json.loads(process.stdout.readline())
            self.assertEqual(set(info), {"api", "url", "port", "token", "root"})
            self.assertTrue(info["url"].startswith(f"http://127.0.0.1:{info['port']}/?t="))
            connection = http.client.HTTPConnection("127.0.0.1", info["port"], timeout=30)
            connection.request("GET", "/api/project", headers={"Authorization": "Bearer " + info["token"]})
            answer = connection.getresponse()
            project = json.loads(answer.read())
            self.assertEqual(answer.status, 200)
            self.assertEqual(sorted(item["name"] for item in project["tree"]), ["a.md", "z.md"])
            connection.close()
            self.assertEqual(sorted(path.name for path in self.folder.iterdir()), ["a.md", "z.md"], "serving builds nothing")
        finally:
            process.terminate()
            process.communicate(timeout=30)

    def test_a_new_text_is_served_from_a_folder_of_its_own_until_it_is_saved(self):
        data, home = self.folder / "data", self.folder / "Thesis"
        home.mkdir()
        env = {**os.environ, "XDG_DATA_HOME": str(data), "LOCALAPPDATA": str(data)}
        process = subprocess.Popen([sys.executable, str(ROOT / "pdfmd.py"), "--serve-new"], cwd=self.folder, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                   text=True, encoding="utf-8", env=env)
        try:
            info = json.loads(process.stdout.readline())
            folder = Path(info["folder"])
            self.assertEqual((folder.parent.name, folder.is_relative_to(data), (folder / "untitled.md").read_bytes()), ("unsaved", True, b""))

            def ask(method, path, body=None):
                connection = http.client.HTTPConnection("127.0.0.1", info["port"], timeout=30)
                connection.request(method, path, body=body, headers={"Authorization": "Bearer " + info["token"], "Content-Type": "application/json"})
                answer = connection.getresponse()
                status, text = answer.status, answer.read()
                connection.close()
                return status, json.loads(text)

            self.assertTrue(ask("GET", "/api/project")[1]["unsaved"])
            (folder / "untitled.md").write_text("# New\n", encoding="utf-8")
            place = json.dumps({"file": str(home / "report.md")})
            self.assertEqual(ask("POST", "/api/unsaved", place)[0], 405)
            words = [sys.executable, str(ROOT / "pdfmd.py"), "--api", "POST", "/api/unsaved", place]
            kept = subprocess.run(words, cwd=folder, capture_output=True, text=True, timeout=120, env=env, encoding="utf-8")
            self.assertEqual((kept.returncode, json.loads(kept.stdout)["names"]), (0, {"untitled.md": "report.md"}), kept.stderr)
            self.assertEqual((home / "report.md").read_text(encoding="utf-8"), "# New\n")
            again = subprocess.run(words, cwd=folder, capture_output=True, text=True, timeout=120, env=env, encoding="utf-8")
            self.assertEqual((again.returncode, json.loads(again.stdout)["code"]), (1, "exists"))
            self.assertEqual(ask("DELETE", "/api/unsaved")[0], 200)
            self.assertFalse(folder.exists())
        finally:
            process.terminate()
            process.communicate(timeout=30)
        other = subprocess.run(words, cwd=home, capture_output=True, text=True, timeout=120, env=env, encoding="utf-8")
        self.assertEqual(json.loads(other.stdout)["code"], "saved", "a project is no unsaved text")

    @unittest.skipUnless(os.name == "posix", "a watched process is seen on POSIX only")
    def test_serve_ends_with_the_process_named_by_pdfmd_serve_parent(self):
        """A crashed Mac app left `pdfmd --serve` idling on its port: the app passes its process id, and the server ends with it."""
        helper = subprocess.Popen(["sleep", "300"])
        self.addCleanup(lambda: (helper.kill(), helper.wait()) if helper.poll() is None else None)
        process = subprocess.Popen([sys.executable, str(ROOT / "scripts" / "pdfmd"), "--serve"], cwd=self.folder, stdout=subprocess.PIPE,
                                   stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL, text=True, encoding="utf-8",
                                   env={**os.environ, "PDFMD_SERVE_PARENT": str(helper.pid)})
        self.addCleanup(lambda: (process.kill(), process.wait()) if process.poll() is None else None)
        self.assertIn('"url"', process.stdout.readline(), "the server started and said where it listens")
        import time
        time.sleep(0.8)
        self.assertIsNone(process.poll(), "the process is alive: the server keeps serving")
        helper.kill()
        helper.wait()                                                  # reaped: a zombie would still answer signal 0
        try:
            process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            self.fail("the server outlived the process it was told to watch")

    @unittest.skipUnless(os.name == "posix", "a parent that ends is seen on POSIX only")
    def test_serve_without_the_variable_outlives_its_starter(self):
        """A server started by hand (`nohup pdfmd --serve &`): the shell that started it ends and the server keeps serving."""
        import time
        out = self.folder / "serve.out"
        env = {key: value for key, value in os.environ.items() if key != "PDFMD_SERVE_PARENT"}
        done = subprocess.run(["sh", "-c", 'nohup "$1" "$2" --serve >"$3" 2>/dev/null </dev/null & echo $!', "sh", sys.executable,
                               str(ROOT / "scripts" / "pdfmd"), str(out)], cwd=self.folder, capture_output=True, text=True, encoding="utf-8", timeout=60, env=env)
        pid = int(done.stdout.strip())
        self.addCleanup(lambda: _kill(pid))
        deadline = time.monotonic() + 120                              # a cold start on a loaded CI runner can take a while
        while time.monotonic() < deadline and '"url"' not in (out.read_text(encoding="utf-8") if out.exists() else ""):
            time.sleep(0.1)
        announced = out.read_text(encoding="utf-8") if out.exists() else ""
        if '"url"' not in announced:
            self.fail(f"the server never said where it listens; its output: {announced!r}")
        info = json.loads(announced.splitlines()[0])
        time.sleep(1.5)                                                # several turns of the 0.2 s poll after the starter's end
        self.assertTrue(_alive(pid), "an unwatched server must outlive its starter")
        connection = http.client.HTTPConnection("127.0.0.1", info["port"], timeout=30)
        connection.request("GET", "/api/project", headers={"Authorization": "Bearer " + info["token"]})
        self.assertEqual(answer_status(connection), 200)
        connection.close()
        _kill(pid)

    def test_serve_reads_the_request_limit_from_the_setup(self):
        """`serve-max-request-mb` in the config's options: a body over it is refused by `pdfmd --serve` itself."""
        config = self.folder / "config.yaml"
        config.write_text("options:\n  serve-max-request-mb: 0.001\n", encoding="utf-8")        # about 1 KB
        process = subprocess.Popen([sys.executable, str(ROOT / "scripts" / "pdfmd"), "--serve"], cwd=self.folder, stdout=subprocess.PIPE,
                                   stderr=subprocess.PIPE, stdin=subprocess.DEVNULL, text=True, encoding="utf-8",
                                   env={**os.environ, "PDFMD_CONFIG": str(config)})
        try:
            info = json.loads(process.stdout.readline())
            headers = {"Authorization": "Bearer " + info["token"], "Content-Type": "application/json"}
            for text, status in (("x" * 4000, 413), ("x", 201)):
                connection = http.client.HTTPConnection("127.0.0.1", info["port"], timeout=30)
                connection.request("POST", "/api/file", body=json.dumps({"path": f"n{len(text)}.md", "text": text}), headers=headers)
                self.assertEqual(answer_status(connection), status)
                connection.close()
        finally:
            process.terminate()
            process.communicate(timeout=30)

    def test_the_listing_and_file_limits_come_from_the_setup(self):
        for n in range(5):
            (self.folder / f"n{n}.md").write_text("x" * 3000, encoding="utf-8")
        config = self.folder / "config.yaml"
        def ask(options, path):
            config.write_text("options:\n" + options, encoding="utf-8")
            done = subprocess.run([sys.executable, str(ROOT / "scripts" / "pdfmd"), "--api", "GET", path], cwd=self.folder,
                                  capture_output=True, text=True, encoding="utf-8", env={**os.environ, "PDFMD_CONFIG": str(config)})
            return json.loads(done.stdout)
        self.assertEqual(ask("  serve-max-files: 3\n", "/api/project")["treeTruncated"], 3)
        self.assertNotIn("treeTruncated", ask("  serve-max-files: -1\n", "/api/project"))
        self.assertNotIn("treeTruncated", ask("  serve-max-files: nonsense\n", "/api/project"), "the default is used")
        self.assertEqual(ask("  serve-max-file-mb: 0.002\n", "/api/file?path=n1.md")["code"], "file_too_large")
        self.assertEqual(ask("  serve-max-file-mb: -1\n", "/api/file?path=n1.md")["text"], "x" * 3000)

    def test_large_refused_upload_gets_413_through_the_launcher(self):
        config_home = self.folder / "config"
        config = config_home / "pdfmd" / "config.yaml"
        config.parent.mkdir(parents=True)
        config.write_text("options:\n  serve-max-request-mb: 0.001\n", encoding="utf-8")        # about 1 KB, far under the 4 MB body
        process = subprocess.Popen([sys.executable, str(ROOT / "scripts" / "pdfmd"), "--serve"], cwd=self.folder,
                                   stdout=subprocess.PIPE, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL, text=True, encoding="utf-8",
                                   env={**os.environ, "PDFMD_CONFIG": str(config), "PDFMD_NO_PROMPT": "1"})
        try:
            announcement = process.stdout.readline()
            self.assertTrue(announcement, "--serve could not start; check whether the sandbox blocks socket binding")
            port = json.loads(announcement)["port"]
            body = "x" * (4 * 1024 * 1024)
            for attempt in range(3):
                with self.subTest(attempt=attempt):
                    answer = Http.raw_request(port, f"POST /api/file HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\n"
                                                    f"Content-Length: {len(body)}\r\n\r\n{body}")
                    self.assertIn(b" 413 ", answer.split(b"\r\n")[0])
                    self.assertEqual(json.loads(answer.split(b"\r\n\r\n", 1)[1])["code"], "too_large")
            self.assertEqual(list(self.folder.glob("*.md")), [self.folder / "a.md"], "a refused upload writes nothing")
        finally:
            process.terminate()
            process.communicate(timeout=30)

    def test_serve_wants_a_folder(self):
        done = self.pdfmd("--serve", "no-such-folder")
        self.assertEqual(done.returncode, 2)
        self.assertIn("is not one", done.stderr)


if __name__ == "__main__":
    unittest.main()
