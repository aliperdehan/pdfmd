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
WEB = ROOT / "lib" / "pdfmd_web"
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
    child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
    name.with_name("pids").write_text(f"{os.getpid()} {child.pid}", encoding="utf-8")
    print("waiting", file=sys.stderr, flush=True)
    time.sleep(60)
if name.name == "garbage.md":
    print("not a record"); sys.exit(1)
record = {"api": 1, "status": "ok", "outputs": [], "warnings": [], "error": None, "timings": {"total_s": 1.5}}
if name.name == "broken.md":
    record["warnings"] = [{"id": "tex-exhausted", "message": "failed", "source": None, "line": None},
                          {"id": "tex-error-location", "message": "near line 9", "source": str(name.resolve()), "line": 9}]
    record["error"] = {"id": "build-failed", "message": "Undefined control sequence.", "fix": None}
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


class Jobs(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name).resolve() / "proj"
        (self.root / "sub").mkdir(parents=True)
        for name in ("report.md", "slow.md", "garbage.md", "broken.md", "away.md", "sub/part.md"):
            (self.root / name).write_text("# A\n", encoding="utf-8")
        fake = Path(self.tmp.name) / "fake.py"
        fake.write_text(FAKE, encoding="utf-8")
        self.asked = []

        def command(source, engine):
            self.asked.append((source, engine))
            return [sys.executable, "-X", "utf8", str(fake), str(source)]

        self.core = Core(self.root, build_command=command)
        self.server = Server(self.core, WEB, "tok-123")
        self.thread = threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
        self.thread.start()
        self.addCleanup(self.stop)

    def stop(self):
        self.core.close()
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
        until((self.root / "pids").exists)
        until(lambda: (self.root / "pids").read_text(encoding="utf-8").count(" ") == 1)
        pids = [int(pid) for pid in (self.root / "pids").read_text(encoding="utf-8").split()]
        # one build at a time: the second is told which one runs
        status, busy, _ = self.ask("POST", "/api/build", {"file": "report.md"})
        self.assertEqual((status, busy["code"], busy["job"]), (409, "build_running", job))
        self.assertEqual(self.ask("GET", f"/api/job/{job}")[1]["state"], "running")
        self.assertEqual(self.ask("DELETE", f"/api/job/{job}")[0], 200)
        end = self.events(job)[-1]
        self.assertEqual((end[1], end[2]["ok"], end[2]["stopped"], end[2]["error"]["id"]), ("end", False, True, "build-stopped"))
        until(lambda: not any(alive(pid) for pid in pids))
        self.assertEqual(self.ask("DELETE", f"/api/job/{job}")[0], 200, "stopping twice is no error")
        self.assertTrue(self.events(self.start("report.md"))[-1][2]["ok"], "the next build starts")

    @unittest.skipIf(os.name == "nt", "asks ps about the processes")
    def test_closing_the_project_stops_its_build(self):
        self.start("slow.md")
        until(lambda: (self.root / "pids").exists() and " " in (self.root / "pids").read_text(encoding="utf-8"))
        pids = [int(pid) for pid in (self.root / "pids").read_text(encoding="utf-8").split()]
        self.core.close()
        until(lambda: not any(alive(pid) for pid in pids))

    def test_what_is_refused(self):
        for body, status, code in (({"file": "report.md", "args": ["--shell"]}, 400, "body"), ({"file": "ghost.md"}, 404, "no_file"),
                                   ({"file": "../x.md"}, 403, "outside"), ({}, 400, "path"), ({"file": "sub"}, 404, "no_file"),
                                   ({"file": "report.md", "engine": 5}, 400, "body"), ({"file": "report.md", "engine": "a\0b"}, 400, "body")):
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

    def test_a_core_without_a_builder_says_so(self):
        status, answer = Core(self.root).handle("POST", "/api/build", {"file": "report.md"})
        self.assertEqual((status, answer["code"]), (501, "no_build"))


class CommandLine(unittest.TestCase):
    def serve(self, folder):
        process = subprocess.Popen([sys.executable, str(ROOT / "scripts" / "pdfmd"), "--serve"], cwd=folder, stdin=subprocess.DEVNULL,
                                   stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8",
                                   env={**os.environ, "PDFMD_CONFIG": ""})
        self.addCleanup(lambda: (process.kill() if process.poll() is None else None, process.communicate(timeout=30)))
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
            job = json.loads(self.request(info, "POST", "/api/build", {"file": "doc.md", "engine": "inkmd"}))["job"]
            found = parse_events(self.request(info, "GET", f"/api/job/{job}/events"))
            self.assertEqual((found[-1][1], found[-1][2]["ok"], found[-1][2]["pdf"]), ("end", True, "doc.pdf"), found)
            self.assertTrue((folder / "doc.pdf").read_bytes().startswith(b"%PDF-"))
            if os.name != "nt":                       # a server told to end closes the project (and with it a build) and says 0
                process.send_signal(signal.SIGTERM)
                self.assertEqual(process.wait(30), 0)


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
const context = {FIXTURES: {settingsSchema: []}, location: {protocol: "http:", hash: ""}, performance, EventSource, setTimeout, clearTimeout,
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
  assert.deepEqual([r.ok, r.output, r.seconds], [true, "a b.pdf", 2.5]);
  assert.match(api.pdfUrl(), /^\/api\/raw\?path=a%20b\.pdf&v=/);

  done = api.build({file: "a.md"}, () => {}); await tick(); await api.stopBuild();
  assert.deepEqual(plain(asked.at(-1)), ["DELETE", "/api/job/ab12", null]);
  streams[1].on.end({data: JSON.stringify({ok: false, stopped: true, pdf: null, place: null, error: {id: "build-stopped", message: "stopped"}, result: null})});
  r = await done; assert.deepEqual([r.ok, r.stopped], [false, true]);

  done = api.build({file: "a.md"}, () => {}); await tick();
  streams[2].on.end({data: JSON.stringify({ok: false, pdf: null, place: {file: "a.md", line: 9}, error: {message: "Undefined"}, result: {timings: {}}})});
  r = await done; assert.deepEqual(plain([r.failed, r.message, r.place]), [true, "Undefined", {file: "a.md", line: 9}]);

  let release; gate = new Promise(r => { release = r; });          // Stop pressed before the server has answered the start
  done = api.build({file: "a.md"}, () => {}); const stopping = api.stopBuild(); await tick();
  assert.equal(asked.at(-1)[0], "POST"); release(); await stopping;
  assert.deepEqual(plain(asked.at(-1)), ["DELETE", "/api/job/ab12", null]); gate = null; await tick();
  streams[3].on.end({data: JSON.stringify({ok: false, stopped: true, pdf: null, place: null, error: {message: "stopped"}, result: null})}); await done;
  const before = asked.length; await api.stopBuild(); assert.equal(asked.length, before, "nothing runs: nothing is asked");

  started = {status: 409, body: {error: "a build is running", code: "build_running", job: "ab12"}};
  r = await api.build({file: "a.md"}, () => {}); assert.deepEqual([r.ok, r.failed, r.message], [false, true, "a build is running"]);

  started = {status: 202, body: {job: "cd34"}};
  done = api.build({file: "a.md"}, () => {}); await tick();
  await streams[4].onerror(); assert.ok(!streams[4].closed, "the server is there: the stream comes back by itself");
  alive = false; await streams[4].onerror();
  r = await done; assert.deepEqual([r.ok, r.failed, streams[4].closed], [false, true, true]); assert.match(r.message, /server/);
})().catch(e => {console.error(e); process.exitCode = 1;});
'''
        done = subprocess.run([NODE, "-e", script, str(WEB)], stdin=subprocess.DEVNULL, capture_output=True, text=True,
                              encoding="utf-8", timeout=30, env={**os.environ})
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)


if __name__ == "__main__":
    unittest.main()
