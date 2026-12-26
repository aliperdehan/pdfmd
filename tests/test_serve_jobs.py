"""A build started over HTTP: a job that streams its lines, ends with the result record and can be stopped (Colophon's Build)."""

from __future__ import annotations

import http.client
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # tests/, for isolation_support
import isolation_support  # noqa: E402,F401  (the run's own cache, config and data folders: never the real ones)

ROOT = Path(__file__).resolve().parent.parent
WEB = ROOT / "gui" / "web"
sys.path.insert(0, str(ROOT / "lib"))

from pdfmd_serve import Core, Server  # noqa: E402

NODE = shutil.which("node")
TOKEN = {"Authorization": "Bearer tok-123"}

# what stands in for pdfmd: lines on stderr, the record on stdout, and (for `slow.md`) a child that would outlive it
FAKE = r'''
import json, os, subprocess, sys, time
from pathlib import Path
name = Path(sys.argv[1])
print("AUTO  engine", file=sys.stderr, flush=True)
if name.name == "slow.md":
    sleep = [sys.executable, "-c", "import time; time.sleep(60)"]
    child, apart = subprocess.Popen(sleep), subprocess.Popen(sleep, start_new_session=os.name != "nt")      # a browser is started apart
    scratch = name.with_name(".scratch"); scratch.write_text("x", encoding="utf-8")
    name.with_name("pids").write_text(f"{os.getpid()} {child.pid} {apart.pid} .", encoding="utf-8")
    try:
        time.sleep(60)
    finally:
        print("Traceback of the interruption", file=sys.stderr, flush=True)
        scratch.unlink()              # what pdfmd tidies up when it is interrupted
if name.name == "held.md":            # the build has ended, but something it left behind still holds its pipes
    left = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
    name.with_name("pids").write_text(f"{left.pid} .", encoding="utf-8")
    sys.exit(1)
if name.name == "odd.md":
    print(json.dumps({"outputs": [{"format": "pdf"}], "warnings": 5, "error": None})); sys.exit(0)
if name.name == "garbage.md":
    print("not a record"); sys.exit(1)
record = {"api": 1, "status": "ok", "outputs": [], "warnings": [], "error": None, "timings": {"total_s": 1.5}}
if name.name == "broken.md":
    record["warnings"] = [{"id": "tex-exhausted", "message": "failed", "source": None, "line": None},
                          {"id": "tex-error-location", "message": "near line 9", "source": str(name.resolve()), "line": 9}]
    record["error"] = {"id": "build-failed", "message": "Undefined control sequence.", "fix": None}
elif name.name == "fallback.md":
    record["outputs"] = [{"path": str(name.resolve().with_suffix(".pdf")), "format": "pdf"}]
    record["warnings"] = [{"id": "something", "message": "elsewhere", "source": str(name.resolve()), "line": 2}]
    record["notice"] = {"id": "engine-fallback", "summary": "Built with typst", "source": str(name.resolve()), "line": 9}
elif name.name == "away.md":
    record["outputs"] = [{"path": str(name.resolve().parent.parent / "away.pdf"), "format": "pdf"}]
else:
    record["outputs"] = [{"path": str(name.resolve().with_suffix(".pdf")), "format": "pdf"}]
print("OK    " + name.name + "  Ω", file=sys.stderr, flush=True)
print(json.dumps(record))
'''


def alive(pid: int) -> bool:
    """A killed child whose parent has not collected it yet is a zombie: it is dead for this question."""
    done = subprocess.run(["ps", "-o", "stat=", "-p", str(pid)], capture_output=True, text=True, encoding="utf-8")
    return bool(done.stdout.strip()) and not done.stdout.strip().startswith("Z")


def until(condition, seconds=20):
    end = time.monotonic() + seconds
    while not condition():
        if time.monotonic() > end:
            raise AssertionError("waited too long")
        time.sleep(0.02)


def parse_events(text: str) -> list[tuple[str, str, object]]:
    found = []
    for block in text.split("\n\n"):
        fields = dict(line.split(": ", 1) for line in block.splitlines() if ": " in line)
        if "event" in fields:
            found.append((fields["id"], fields["event"], json.loads(fields["data"])))
    return found


def heed_interrupts(case):
    """A test run started in the background ignores SIGINT, and so would every process below it."""
    if signal.getsignal(signal.SIGINT) == signal.SIG_IGN:
        signal.signal(signal.SIGINT, signal.default_int_handler)
        case.addCleanup(signal.signal, signal.SIGINT, signal.SIG_IGN)


class Jobs(unittest.TestCase):
    def setUp(self):
        heed_interrupts(self)
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name).resolve() / "proj"
        (self.root / "sub").mkdir(parents=True)
        for name in ("report.md", "slow.md", "garbage.md", "broken.md", "away.md", "held.md", "odd.md", "sub/part.md"):
            (self.root / name).write_text("# A\n", encoding="utf-8")
        fake = Path(self.tmp.name) / "fake.py"
        fake.write_text(FAKE, encoding="utf-8")
        self.asked = []

        def command(source, engine, **export):
            self.asked.append((source, engine, export) if export else (source, engine))
            return [sys.executable, "-X", "utf8", str(fake), str(source)]

        self.core = Core(self.root, build_command=command)
        self.server = Server(self.core, WEB, "tok-123")
        self.thread = threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
        self.thread.start()
        self.addCleanup(self.stop)

    def pids(self):
        file = self.root / "pids"
        until(lambda: file.exists() and file.read_text(encoding="utf-8").endswith("."))
        return [int(pid) for pid in file.read_text(encoding="utf-8").split()[:-1]]

    def stop(self):
        self.core.close()
        if self.core.job is not None:
            self.core.job.process.wait(30)       # Windows removes no folder that a process still works in
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(5)

    def ask(self, method, path, body=None, headers=TOKEN):
        connection = http.client.HTTPConnection("127.0.0.1", self.server.server_address[1], timeout=30)
        try:
            connection.request(method, path, body=None if body is None else json.dumps(body), headers=dict(headers))
            response = connection.getresponse()
            data = response.read().decode("utf-8")
            kind = response.getheader("Content-Type")
            return response.status, (json.loads(data) if kind.startswith("application/json") else data), kind
        finally:
            connection.close()

    def start(self, file, **more):
        status, answer, _ = self.ask("POST", "/api/build", {"file": file, **more})
        self.assertEqual(status, 202, answer)
        return answer["job"]

    def events(self, job, headers=()):
        status, text, kind = self.ask("GET", f"/api/job/{job}/events", headers={**TOKEN, **dict(headers)})
        self.assertEqual((status, kind), (200, "text/event-stream; charset=utf-8"))
        return parse_events(text)

    def test_the_lines_come_first_and_the_record_ends_the_stream(self):
        job = self.start("report.md", engine="typst")
        found = self.events(job)
        self.assertEqual([(kind, data) for _, kind, data in found[:-1]], [("line", "AUTO  engine"), ("line", "OK    report.md  Ω")])
        self.assertEqual(found[-1][1], "end")
        end = found[-1][2]
        self.assertEqual((end["ok"], end["pdf"], end["result"]["status"], end["error"]), (True, "report.pdf", "ok", None))
        self.assertEqual(self.asked, [(self.root / "report.md", "typst")])
        # who asks later, or does not stream, gets the same
        status, whole, _ = self.ask("GET", f"/api/job/{job}")
        self.assertEqual((status, whole["state"], whole["lines"], whole["pdf"]), (200, "ended", ["AUTO  engine", "OK    report.md  Ω"], "report.pdf"))
        self.assertEqual(self.events(job, {"Last-Event-ID": "0"}), found[1:], "a stream that broke goes on where it was")

    def test_a_build_by_another_engine_names_the_place_of_its_notice(self):
        (self.root / "fallback.md").write_text("x\n", encoding="utf-8")
        (self.root / "fallback.pdf").write_bytes(b"%PDF")
        end = self.events(self.start("fallback.md"))[-1][2]
        self.assertEqual((end["ok"], end["pdf"], end["place"]), (True, "fallback.pdf", {"file": "fallback.md", "line": 9}))

    def test_a_failure_names_the_file_and_the_line(self):
        end = self.events(self.start("broken.md"))[-1][2]
        self.assertEqual((end["ok"], end["pdf"], end["place"]), (False, None, {"file": "broken.md", "line": 9}))
        self.assertEqual(end["error"]["message"], "Undefined control sequence.")

    def test_a_pdf_outside_the_project_has_no_project_name(self):
        end = self.events(self.start("away.md"))[-1][2]
        self.assertEqual((end["ok"], end["pdf"]), (True, None))

    def test_an_answer_that_is_no_record_is_a_failed_build(self):
        end = self.events(self.start("garbage.md"))[-1][2]
        self.assertEqual((end["ok"], end["error"]["id"], end["result"]), (False, "build-failed", None))

    @unittest.skipIf(os.name == "nt", "asks ps about the processes")
    def test_a_stopped_build_ends_with_everything_it_started(self):
        job = self.start("slow.md")
        pids = self.pids()
        # one build at a time: the second is told which one runs
        status, busy, _ = self.ask("POST", "/api/build", {"file": "report.md"})
        self.assertEqual((status, busy["code"], busy["job"]), (409, "build_running", job))
        self.assertEqual(self.ask("GET", f"/api/job/{job}")[1]["state"], "running")
        self.assertEqual(self.ask("DELETE", f"/api/job/{job}")[0], 200)
        end = self.events(job)[-1]
        self.assertNotIn("Traceback", str(self.events(job)))
        self.assertEqual((end[1], end[2]["ok"], end[2]["stopped"], end[2]["error"]["id"]), ("end", False, True, "build-stopped"))
        until(lambda: not any(alive(pid) for pid in pids))
        self.assertFalse((self.root / ".scratch").exists(), "it was asked to end before it was killed, and tidied up")
        self.assertEqual(self.ask("DELETE", f"/api/job/{job}")[0], 200, "stopping twice is no error")
        self.assertTrue(self.events(self.start("report.md"))[-1][2]["ok"], "the next build starts")

    @unittest.skipIf(os.name == "nt", "asks ps about the processes")
    def test_closing_the_project_stops_its_build(self):
        self.start("slow.md")
        pids = self.pids()
        self.core.close()
        until(lambda: not any(alive(pid) for pid in pids))
        status, answer, _ = self.ask("POST", "/api/build", {"file": "report.md"})
        self.assertEqual((status, answer["code"]), (503, "closing"), "nothing starts after the end")

    @unittest.skipIf(os.name == "nt", "asks ps about the processes")
    def test_a_build_whose_pipes_are_held_can_be_stopped(self):
        job = self.start("held.md")
        pids = self.pids()
        until(lambda: self.core.job.process.poll() is not None)
        self.assertEqual(self.ask("GET", f"/api/job/{job}")[1]["state"], "running")
        self.ask("DELETE", f"/api/job/{job}")
        self.assertTrue(self.events(job)[-1][2]["stopped"])
        until(lambda: not any(alive(pid) for pid in pids))
        self.assertTrue(self.events(self.start("report.md"))[-1][2]["ok"])

    def test_a_record_of_an_unknown_shape_ends_the_build_all_the_same(self):
        end = self.events(self.start("odd.md"))[-1][2]
        self.assertEqual((end["ok"], end["error"]["id"]), (False, "build-failed"))

    def test_what_is_refused(self):
        for body, status, code in (({"file": "report.md", "args": ["--shell"]}, 400, "body"), ({"file": "ghost.md"}, 404, "no_file"),
                                   ({"file": "../x.md"}, 403, "outside"), ({}, 400, "path"), ({"file": "sub"}, 404, "no_file"),
                                   ({"file": "report.md", "engine": 5}, 400, "body"), ({"file": "report.md", "engine": "a\0b"}, 400, "body"),
                                   ({"file": "report.md", "engine": "./pdflatex"}, 400, "body"), ({"file": "report.md", "engine": "sub\\x.exe"}, 400, "body"),
                                   ({"file": "report.md", "engine": "--shell-escape"}, 400, "body")):
            with self.subTest(body=body):
                answer = self.ask("POST", "/api/build", body)
                self.assertEqual((answer[0], answer[1]["code"]), (status, code))
        self.assertEqual(self.asked, [], "nothing was started")
        self.assertEqual(self.ask("GET", "/api/job/0123456789abcdef")[1]["code"], "no_job")
        self.assertEqual(self.ask("GET", "/api/job/0123456789abcdef/events")[0], 404)
        self.assertEqual(self.ask("PUT", "/api/job/0123456789abcdef", {})[0], 405)
        self.assertEqual(self.ask("GET", "/api/build")[0], 405)
        job = self.start("report.md")
        self.assertEqual(self.ask("GET", f"/api/job/{job}/events", headers={})[0], 403, "the stream needs the token")
        self.assertEqual(self.ask("POST", "/api/build", {"file": "report.md"}, {**TOKEN, "Origin": "http://evil.example"})[0], 403)

    def test_the_export_table(self):
        status, answer, _ = self.ask("GET", "/api/formats")
        rows = answer["formats"]
        self.assertEqual((status, len({row["id"] for row in rows})), (200, len(rows)))
        self.assertEqual([row["id"] for row in rows][:2], ["md", "pdf"])
        for row in rows:
            self.assertEqual(set(row), {"id", "title", "extension", "menu", "pdfmd", "needs"})
            self.assertTrue(row["pdfmd"] == ["--merge"] or row["pdfmd"][0] == "-t", row)

    def test_an_export_names_a_format_and_a_file(self):
        self.events(self.start("report.md", format="docx", output="sub/out.docx"))
        self.events(self.start("report.md", format="pdf:typst", output="report.pdf"))
        self.assertEqual(self.asked, [(self.root / "report.md", "", {"words": ("-t", "docx"), "output": self.root / "sub/out.docx"}),
                                      (self.root / "report.md", "", {"words": ("-t", "pdf", "-e", "typst"), "output": self.root / "report.pdf"})])

    def test_an_export_replaces_a_file_only_when_told_to(self):
        (self.root / "out.docx").write_bytes(b"mine")
        (self.root / "pic").mkdir()
        for output, format, there in (("out.docx", "docx", "out.docx"), ("sub/../out.docx", "docx", "out.docx"), ("pic.png", "png", "pic/")):
            with self.subTest(output=output):
                body = {"file": "report.md", "format": format, "output": output}
                status, answer, _ = self.ask("POST", "/api/build", body)
                self.assertEqual((status, answer["code"], answer["exists"]), (409, "exists", there))
                self.assertEqual(self.asked, [])
                self.events(self.start(**body, replace=True))
                self.assertEqual(len(self.asked), 1)
                self.asked.clear()
        self.events(self.start("report.md", format="docx", output="pic.docx"))      # a folder of that name is in the way of pictures only

    def test_what_an_export_refuses(self):
        export = {"file": "report.md", "format": "docx", "output": "a.docx"}
        for change, status, code in (({"format": "exe"}, 400, "format"), ({"format": ["docx"]}, 400, "format"), ({"format": None}, 400, "format"),
                                     ({"output": "../a.docx"}, 403, "outside"), ({"output": ".git/a.docx"}, 403, "outside"), ({"output": ""}, 400, "path"),
                                     ({"output": None}, 400, "path"), ({"output": "sub"}, 400, "output"), ({"output": "."}, 400, "output"),
                                     ({"output": "report.md", "replace": True}, 400, "output_is_source"),
                                     ({"output": "sub/../report.md", "replace": True}, 400, "output_is_source"),
                                     ({"engine": "typst"}, 400, "body"), ({"replace": "yes"}, 400, "body"), ({"words": ["--lua-filter=x"]}, 400, "body")):
            with self.subTest(change=change):
                answer = self.ask("POST", "/api/build", {**export, **change})
                self.assertEqual((answer[0], answer[1]["code"]), (status, code))
        self.assertEqual(self.ask("POST", "/api/build", {"file": "report.md", "output": "a.pdf"})[1]["code"], "body")
        self.assertEqual(self.asked, [], "nothing was started")

    def test_a_core_without_a_builder_says_so(self):
        status, answer = Core(self.root).handle("POST", "/api/build", {"file": "report.md"})
        self.assertEqual((status, answer["code"]), (501, "no_build"))


class CommandLine(unittest.TestCase):
    def serve(self, folder):
        process = subprocess.Popen([sys.executable, str(ROOT / "scripts" / "pdfmd"), "--serve"], cwd=folder, stdin=subprocess.DEVNULL,
                                   stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8",
                                   env={**os.environ, "PDFMD_CONFIG": ""})
        self.addCleanup(process.communicate, timeout=30)
        return process, json.loads(process.stdout.readline())

    def request(self, info, method, path, body=None):
        connection = http.client.HTTPConnection("127.0.0.1", info["port"], timeout=60)
        try:
            connection.request(method, path, body=None if body is None else json.dumps(body), headers={"Authorization": "Bearer " + info["token"]})
            return connection.getresponse().read().decode("utf-8")
        finally:
            connection.close()

    def test_the_server_builds_a_real_document(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory).resolve()
            (folder / "doc.md").write_text("# Hello\n\nText.\n", encoding="utf-8")
            process, info = self.serve(folder)
            self.addCleanup(process.kill)
            job = json.loads(self.request(info, "POST", "/api/build", {"file": "doc.md", "engine": "inkmd"}))["job"]
            found = parse_events(self.request(info, "GET", f"/api/job/{job}/events"))
            self.assertEqual((found[-1][1], found[-1][2]["ok"], found[-1][2]["pdf"]), ("end", True, "doc.pdf"), found)
            self.assertTrue((folder / "doc.pdf").read_bytes().startswith(b"%PDF-"))
            if os.name != "nt":                       # a server told to end closes the project (and with it a build) and says 0
                process.send_signal(signal.SIGTERM)
                self.assertEqual(process.wait(30), 0)
            process.kill()                            # Windows removes no folder that a process still works in
            process.wait(30)

    @unittest.skipIf(os.name == "nt", "signals of POSIX")
    def test_two_signals_at_once_still_end_the_build(self):
        script = r'''
import sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
from pdfmd_serve import Core, run
root = Path(sys.argv[2])
core = Core(root, build_command=lambda source, engine: [sys.executable, "-X", "utf8", str(root.parent / "fake.py"), str(source)])
sys.exit(run(core, root, announce=lambda info: (core.start_build({}, {"file": "slow.md"}), print("ready", flush=True))))
'''
        for pair, ignored in (((signal.SIGHUP, signal.SIGTERM), False), ((signal.SIGINT, signal.SIGINT), False),
                              ((signal.SIGTERM, signal.SIGHUP), False), ((signal.SIGINT, signal.SIGTERM), True)):
            before = signal.signal(signal.SIGINT, signal.SIG_IGN if ignored else signal.default_int_handler)
            self.addCleanup(signal.signal, signal.SIGINT, before)
            with self.subTest(pair=pair, ignored=ignored), tempfile.TemporaryDirectory() as directory:
                root = Path(directory).resolve() / "proj"
                root.mkdir()
                (root / "slow.md").write_text("# A\n", encoding="utf-8")
                (root.parent / "fake.py").write_text(FAKE, encoding="utf-8")
                server = subprocess.Popen([sys.executable, "-c", script, str(ROOT / "lib"), str(root)], stdout=subprocess.PIPE, text=True, encoding="utf-8")
                try:
                    self.assertEqual(server.stdout.readline().strip(), "ready")
                    until(lambda: (root / "pids").exists() and (root / "pids").read_text(encoding="utf-8").endswith("."))
                    pids = [int(pid) for pid in (root / "pids").read_text(encoding="utf-8").split()[:-1]]
                    for number in pair:
                        server.send_signal(number)
                        time.sleep(0.005)
                    # The second signal may come when the server has ended its build and given the signals back: it ends the process then.
                    self.assertIn(server.wait(30), (0, -pair[1]))
                    self.assertFalse((root / ".scratch").exists(), "the build could tidy up")
                    until(lambda: not any(alive(pid) for pid in pids))
                finally:
                    server.kill()
                    server.communicate(timeout=30)


@unittest.skipUnless(NODE, "needs node")
class Page(unittest.TestCase):
    def test_the_page_follows_a_build_and_can_stop_it(self):
        script = r'''
const fs = require("fs"), path = require("path"), vm = require("vm"), assert = require("assert");
const asked = [], streams = [];
let started = {status: 202, body: {job: "ab12"}}, alive = true, gate = null;
class EventSource {
  constructor(url) { this.url = url; this.on = {}; streams.push(this); }
  addEventListener(kind, f) { this.on[kind] = f; }
  close() { this.closed = true; }
}
const context = {FIXTURES: {settingsSchema: [], syntaxes: {roles: []}}, location: {protocol: "http:", hash: ""}, performance, EventSource, setTimeout, clearTimeout,
  fetch: async (url, opts = {}) => {
    asked.push([opts.method || "GET", url, opts.body ? JSON.parse(opts.body) : null]);
    if (url === "/api/build" && gate) await gate;
    if (url === "/api/build") return {ok: started.status < 400, status: started.status, json: async () => started.body};
    if (url.startsWith("/api/job/") && !alive) throw new Error("no server");
    return {ok: true, status: 200, json: async () => ({api: 1})};
  }};
context.window = context;
vm.runInNewContext(fs.readFileSync(path.join(process.argv[1], "js/api.js"), "utf8"), context);
const api = context.api, tick = () => new Promise(r => setTimeout(r, 5)), plain = v => JSON.parse(JSON.stringify(v));
(async () => {
  let lines = [], done = api.build({file: "a.md", engine: "typst"}, l => lines.push(l)); await tick();
  assert.deepEqual(plain(asked.at(-1)), ["POST", "/api/build", {file: "a.md", engine: "typst"}]);
  assert.equal(streams[0].url, "/api/job/ab12/events");
  streams[0].on.line({data: '"AUTO  engine"'});
  streams[0].on.end({data: JSON.stringify({ok: true, pdf: "a b.pdf", place: null, error: null, result: {timings: {total_s: 2.5}}})});
  let r = await done;
  assert.deepEqual(lines, ["AUTO  engine"]); assert.equal(streams[0].closed, true);
  assert.deepEqual([r.ok, r.output, r.seconds, r.summary], [true, "a b.pdf", 2.5, ""]);
  assert.match(api.pdfUrl(), /^\/api\/raw\?path=a%20b\.pdf&v=/);

  done = api.build({file: "a.md"}, () => {}); await tick(); await api.stopBuild();
  assert.deepEqual(plain(asked.at(-1)), ["DELETE", "/api/job/ab12", null]);
  streams[1].on.end({data: JSON.stringify({ok: false, stopped: true, pdf: null, place: null, error: {id: "build-stopped", message: "stopped"}, result: null})});
  r = await done; assert.deepEqual([r.ok, r.stopped], [false, true]);

  done = api.build({file: "a.md"}, () => {}); await tick();
  streams[2].on.end({data: JSON.stringify({ok: false, pdf: null, place: {file: "a.md", line: 9}, error: {message: "Undefined", summary: "Undefined: \\\\x"}, result: {timings: {}}})});
  r = await done; assert.deepEqual(plain([r.failed, r.message, r.summary, r.place]), [true, "Undefined", "Undefined: \\\\x", {file: "a.md", line: 9}]);

  const shownPdf = api.pdfUrl().replace(/&v=.*/, ""); let begun = 0;           // an export: another body, and the PDF beside the text stays
  done = api.build({file: "a.md", format: "pdf:typst", output: "b.pdf", started: () => begun++}, () => {}); await tick();
  assert.deepEqual(plain(asked.at(-1)), ["POST", "/api/build", {file: "a.md", format: "pdf:typst", output: "b.pdf", replace: false}]); assert.equal(begun, 1);
  streams.at(-1).on.end({data: JSON.stringify({ok: true, pdf: "b.pdf", outputs: ["b.pdf"], place: null, error: null, result: {timings: {total_s: 1}}})});
  r = await done; assert.deepEqual(plain(r.outputs), ["b.pdf"]); assert.equal(api.pdfUrl().replace(/&v=.*/, ""), shownPdf); const seen = streams.length;
  for (const [code, more] of [["exists", {exists: "b.pdf"}], ["build_running", {job: "ff"}]]) {
    started = {status: 409, body: {error: "no", code, ...more}}; r = await api.build({file: "a.md", format: "pdf", output: "b.pdf", started: () => begun++}, () => {});
    assert.deepEqual([r.ok, r.code, r.exists], [false, code, more.exists]); }
  assert.equal(begun, 1); assert.equal(streams.length, seen, "another build is not taken for the export"); started = {status: 202, body: {job: "ab12"}};

  let release; gate = new Promise(r => { release = r; });          // Stop pressed before the server has answered the start
  done = api.build({file: "a.md"}, () => {}); const stopping = api.stopBuild(); await tick();
  assert.equal(asked.at(-1)[0], "POST"); release(); await stopping;
  assert.deepEqual(plain(asked.at(-1)), ["DELETE", "/api/job/ab12", null]); gate = null; await tick();
  streams.at(-1).on.end({data: JSON.stringify({ok: false, stopped: true, pdf: null, place: null, error: {message: "stopped"}, result: null})}); await done;
  const before = asked.length; await api.stopBuild(); assert.equal(asked.length, before, "nothing runs: nothing is asked");

  started = {status: 404, body: {error: "no such file", code: "no_file"}};
  r = await api.build({file: "a.md"}, () => {}); assert.deepEqual([r.ok, r.failed, r.message], [false, true, "no such file"]);

  // the page was loaded again while a build ran: it follows that one, and can stop it
  started = {status: 409, body: {error: "a build is running", code: "build_running", job: "0ld1"}}; lines = [];
  done = api.build({file: "a.md"}, l => lines.push(l)); await tick();
  assert.equal(streams.at(-1).url, "/api/job/0ld1/events"); assert.match(lines[0], /already running/);
  await api.stopBuild(); assert.deepEqual(plain(asked.at(-1)), ["DELETE", "/api/job/0ld1", null]);
  streams.at(-1).on.end({data: JSON.stringify({ok: true, pdf: "a.pdf", place: {file: "a.md", line: 3}, error: null, result: {timings: {total_s: 1}, notice: {summary: "Built with typst"}}})});
  r = await done; assert.deepEqual(plain([r.ok, r.summary, r.place]), [true, "Built with typst", {file: "a.md", line: 3}]);

  started = {status: 202, body: {job: "cd34"}};
  done = api.build({file: "a.md"}, () => {}); await tick();
  await streams.at(-1).onerror(); assert.ok(!streams.at(-1).closed, "the server is there: the stream comes back by itself");
  alive = false; await streams.at(-1).onerror();
  r = await done; assert.deepEqual([r.ok, r.failed, streams.at(-1).closed], [false, true, true]); assert.match(r.message, /server/);
})().catch(e => {console.error(e); process.exitCode = 1;});
'''
        done = subprocess.run([NODE, "-e", script, str(WEB)], stdin=subprocess.DEVNULL, capture_output=True, text=True,
                              encoding="utf-8", timeout=30, env={**os.environ})
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)


if __name__ == "__main__":
    unittest.main()
