"""The HTTP side of `pdfmd --serve`: 127.0.0.1 only, a random port, a random token, the page of `pdfmd_web` and the JSON of `core`.

The token travels once, in the URL that pdfmd prints (`?t=...`); the server answers it with an HttpOnly, SameSite=Strict cookie and a
redirect, so the page never handles it. A script may send `Authorization: Bearer TOKEN` instead. The handler checks Host, Origin
when supplied, the request target and the token before processing the body. No CORS header is sent. The request body cap is
`serve-max-request-mb`. With zero, requests carrying a body are refused (403, a read-only studio). A negative number is no
limit. On a POSIX system the server
stops when the process named by the environment variable PDFMD_SERVE_PARENT is gone (the Mac app that crashed: Colophon sets it to its
own process id), instead of idling on its port. Without the variable (a terminal, `nohup`, a script) nothing is watched.
"""

from __future__ import annotations

import hmac
import json
import os
import re
import secrets
import signal
import socket
import sys
import threading
import time
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from socketserver import TCPServer
from urllib.parse import parse_qsl, urlencode, urlsplit

from .core import API_VERSION, ApiError, Core
from pdfmd_log import emit

# Written out: on Windows `mimetypes` reads the registry, where a program may have set .js to text/plain.
MIME = {
    ".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8",
    ".json": "application/json; charset=utf-8", ".svg": "image/svg+xml", ".png": "image/png", ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg", ".gif": "image/gif", ".ico": "image/x-icon", ".pdf": "application/pdf", ".txt": "text/plain; charset=utf-8",
    ".woff2": "font/woff2", ".woff": "font/woff", ".map": "application/json",
}

# The page and its own files only: a document's raw HTML (CommonMark allows it) cannot run a script that holds the token.
CSP = ("default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; font-src 'self' data:; "
       "frame-src 'self' blob:; object-src 'none'; base-uri 'self'; form-action 'none'; connect-src 'self'; worker-src 'self' blob:")


# The default of the setting `serve-max-request-mb`: the largest request body, in MB (a whole file's text in a save, the text of a
# render). 0: request bodies are switched off (every request that carries one is refused; the studio is read-only). A negative
# number: no limit.
MAX_REQUEST_MB = 100

# Transport cleanup after the response has already been sent, not a request acceptance policy. A single short deadline keeps a
# stalled/trickling upload from holding a handler; the chunk size bounds temporary memory, not the amount a client may upload.
LINGER_SECONDS = 1.0
LINGER_CHUNK_BYTES = 64 * 1024


class ParentGone(Exception):
    """The program that started the server has ended: serve_forever stops (raised from its own loop, as shutdown() there would wait
    for itself)."""


def watched_parent() -> int | None:
    """The process id in PDFMD_SERVE_PARENT, on POSIX only (os.kill with signal 0 would end a process on Windows); a value that is not
    a positive integer is ignored with one warning."""
    value = os.environ.get("PDFMD_SERVE_PARENT", "").strip()
    if not value or os.name != "posix":
        return None
    try:
        pid = int(value)
        if pid <= 0:
            raise ValueError(value)
    except ValueError:
        emit("warning", "serve-parent-invalid", f"WARN  PDFMD_SERVE_PARENT is not a positive process id ({value!r}): the server does not watch a parent", file=sys.stderr)
        return None
    return pid


def process_exists(pid: int) -> bool:
    """Signal 0 only asks: a process of another user exists (PermissionError)."""
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


class Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = False

    def __init__(self, core: Core, web_root: Path, token: str, max_body: int | None = None):
        super().__init__(("127.0.0.1", 0), Handler)
        self.core, self.web_root, self.token = core, Path(web_root).resolve(), token
        self.max_body = max_body if max_body is None or max_body >= 0 else None      # None: no limit; 0: no body at all
        # the process whose end ends the server: only the one PDFMD_SERVE_PARENT names (the app that started it), never the shell's
        self.parent = watched_parent()

    def server_bind(self) -> None:
        """Without HTTPServer's own step, which asks the network for this computer's name: where nothing answers, that takes half a minute."""
        TCPServer.server_bind(self)
        self.server_name, self.server_port = self.server_address[:2]

    def service_actions(self) -> None:
        """Called by serve_forever at every turn of its loop (its poll interval), so the parent is looked at without a clock of its own."""
        super().service_actions()
        if self.parent is not None and not process_exists(self.parent):
            raise ParentGone

    @property
    def hosts(self) -> set:
        port = self.server_address[1]
        return {f"127.0.0.1:{port}", f"localhost:{port}"}


class Handler(BaseHTTPRequestHandler):
    server: Server
    protocol_version = "HTTP/1.1"
    server_version = "pdfmd"

    def log_message(self, format, *args):      # silent: stdout carries the one JSON line, stderr is for real trouble
        pass

    # ---- answers ----------------------------------------------------------------------------------------------------------------

    def send_head(self, status: int, length: int, mime: str, headers: dict | None = None) -> None:
        self.send_response(status)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(length))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", CSP)
        for key, value in (headers or {}).items():
            self.send_header(key, value)
        self.end_headers()

    def send(self, status: int, data: bytes, mime: str, headers: dict | None = None) -> None:
        self.send_head(status, len(data), mime, headers)
        if self.command != "HEAD":
            self.wfile.write(data)

    def send_file(self, status: int, part, mime: str, headers: dict | None = None) -> None:
        """Send an open file (a `stream.FilePart`) in pieces and close it. The length is announced first, so when the file turns out shorter
        the connection is closed: the page then sees a broken answer instead of waiting for the rest."""
        with part.file:
            try:
                self.send_head(status, part.length, mime, headers)
                if self.command != "HEAD" and part.write_to(self.wfile):
                    self.close_connection = True
            except OSError:          # the page went away while the file was sent
                self.close_connection = True

    def send_json(self, status: int, answer: dict, headers: dict | None = None) -> None:
        self.send(status, json.dumps(answer, ensure_ascii=False).encode("utf-8"), MIME[".json"], headers)

    def refuse(self, status: int, code: str, message: str) -> None:
        self.send_json(status, {"api": API_VERSION, "error": message, "code": code})

    def refuse_unread(self, status: int, code: str, message: str) -> None:
        """Deliver the refusal before closing a socket that may still have an upload in flight (otherwise close can reset TCP)."""
        self.close_connection = True
        try:
            self.refuse(status, code, message)
            self.wfile.flush()
            self.connection.shutdown(socket.SHUT_WR)
            # Reuse the default request cap as a cleanup budget even for a tiny/zero configured cap: draining only that tiny
            # amount would still reset an ordinary upload. A larger configured cap also supplies a larger cleanup budget.
            remaining = max(self.server.max_body or 0, MAX_REQUEST_MB * 1024 * 1024)
            deadline = time.monotonic() + LINGER_SECONDS
            while remaining > 0:
                timeout = deadline - time.monotonic()
                if timeout <= 0:
                    break
                self.connection.settimeout(timeout)
                chunk = self.rfile.read1(min(remaining, LINGER_CHUNK_BYTES))
                if not chunk:
                    break
                remaining -= len(chunk)
        except OSError:          # a stalled or disconnected peer needs no further cleanup; the handler will close the socket
            pass

    # ---- checks -----------------------------------------------------------------------------------------------------------------

    @property
    def cookie_name(self) -> str:
        return f"pdfmd_token_{self.server.server_address[1]}"

    def authorised(self) -> bool:
        given = self.headers.get("Authorization", "")
        if given.startswith("Bearer "):
            return hmac.compare_digest(given[7:].encode(), self.server.token.encode())
        jar = SimpleCookie()
        try:
            jar.load(self.headers.get("Cookie", ""))
        except Exception:
            return False
        morsel = jar.get(self.cookie_name)
        return morsel is not None and hmac.compare_digest(morsel.value.encode(), self.server.token.encode())

    def origin_ok(self) -> bool:
        origin = self.headers.get("Origin")
        if origin is None:
            return True
        try:
            parts = urlsplit(origin)
        except ValueError:
            return False
        return parts.netloc in self.server.hosts and parts.scheme == "http"

    # ---- verbs ------------------------------------------------------------------------------------------------------------------

    def handle_any(self) -> None:
        # Reject malformed or oversized lengths using headers alone. Refusals with
        # unread bytes close the connection after the bounded transport cleanup.
        self.body = b""
        size = 0
        length = self.headers.get("Content-Length")
        if length:
            try:
                size = int(length)
            except ValueError:
                size = -1
            if size < 0:                                     # read(-1) would wait for the end of the connection
                return self.refuse_unread(400, "length", "a bad Content-Length")
            limit = self.server.max_body
            if limit == 0 and size > 0:                      # bodies switched off: refused unread, whatever the method
                return self.refuse_unread(403, "bodies_off", "this server takes no request body: the setting serve-max-request-mb is 0, "
                                                      "which switches bodies off (the studio is read-only)")
            if limit is not None and size > limit:           # refused unread: the connection cannot carry another request
                return self.refuse_unread(413, "too_large", f"the request body is {size} bytes, over the limit of {limit} "
                                                     "(the setting serve-max-request-mb)")
        reject = self.refuse_unread if size else self.refuse
        if self.headers.get("Host", "") not in self.server.hosts:
            return reject(403, "host", "this server answers only to 127.0.0.1 and localhost")
        if not self.origin_ok():
            return reject(403, "origin", "a request from another or invalid origin. Open the URL printed by pdfmd --serve.")
        try:
            parts = urlsplit(self.path)
        except ValueError:
            return reject(400, "request-target", "Use a valid request path.")
        query = dict(parse_qsl(parts.query, keep_blank_values=True))
        exchange = "t" in query and self.command in ("GET", "HEAD")
        if exchange:
            if not hmac.compare_digest(query["t"].encode(), self.server.token.encode()):
                return reject(403, "token", "wrong token")
        elif not self.authorised():
            message = "Open the URL that `pdfmd --serve` printed: it carries the token."
            if size:
                return self.refuse_unread(403, "token", message)
            return self.send(403, (message + "\n").encode("utf-8"), MIME[".txt"])
        if size:
            try:
                self.body = self.rfile.read(size)
            except OSError:
                return self.refuse_unread(400, "length", "a bad Content-Length")
        if exchange:                                               # the printed URL: trade the token for the cookie
            rest = urlencode([(k, v) for k, v in query.items() if k != "t"])
            return self.send(302, b"", MIME[".txt"], {
                "Location": parts.path + ("?" + rest if rest else ""),
                "Set-Cookie": f"{self.cookie_name}={self.server.token}; HttpOnly; SameSite=Strict; Path=/"})
        if parts.path == "/api/raw" and self.command in ("GET", "HEAD"):       # a picture or a PDF as it is, not JSON
            try:
                answer, mime = self.server.core.raw(query)
            except ApiError as error:
                return self.refuse(error.status, error.code, error.message)
            return self.send_file(200, answer, mime)
        stream = re.fullmatch(r"/api/job/([0-9a-f]+)/events", parts.path)
        if stream and self.command == "GET":
            return self.events(stream[1])
        if parts.path.startswith("/api/") or parts.path == "/api":
            return self.api(parts)
        if self.command not in ("GET", "HEAD"):
            return self.refuse(405, "method", "the page's files are read only")
        self.static(parts.path)

    do_GET = do_HEAD = do_POST = do_PUT = do_DELETE = handle_any

    def api(self, parts) -> None:
        raw = self.body
        target = parts.path + ("?" + parts.query if parts.query else "")
        status, answer = self.server.core.handle("GET" if self.command == "HEAD" else self.command, target, raw,
                                                range_header=self.headers.get("Range") if self.command == "GET" else None)
        if isinstance(answer, dict):
            headers = {"Content-Range": f"bytes */{answer['size']}", "Accept-Ranges": "bytes"} if status == 416 else None
            return self.send_json(status, answer, headers)
        self.send_file(status, answer, MIME[".pdf"], answer.headers)

    def events(self, ident: str) -> None:
        """`GET /api/job/ID/events`: the build's lines as server-sent events, then its answer. The length is not known, so the connection
        ends with the stream; a browser that lost it comes back with `Last-Event-ID` and reads on."""
        try:
            job = self.server.core.find_job(ident)
        except ApiError as error:
            return self.refuse(error.status, error.code, error.message)
        last = self.headers.get("Last-Event-ID", "")
        self.close_connection = True
        self.send_response(200)
        for key, value in (("Content-Type", "text/event-stream; charset=utf-8"), ("Cache-Control", "no-store"), ("Connection", "close"),
                           ("X-Content-Type-Options", "nosniff"), ("Content-Security-Policy", CSP)):
            self.send_header(key, value)
        self.end_headers()
        try:
            for number, kind, data in job.events(int(last) if last.isascii() and last.isdigit() else -1):
                self.wfile.write(f"id: {number}\nevent: {kind}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n".encode("utf-8"))
                self.wfile.flush()
        except OSError:          # the page was closed: the build goes on, and its answer is kept
            pass

    def static(self, path: str) -> None:
        name = path.lstrip("/") or "index.html"
        root = self.server.web_root
        try:
            target = (root / name).resolve()
            target.relative_to(root)
        except (ValueError, OSError):
            return self.send(404, b"not found\n", MIME[".txt"])
        if not target.is_file() or target.suffix.lower() not in MIME:
            return self.send(404, b"not found\n", MIME[".txt"])
        self.send(200, target.read_bytes(), MIME[target.suffix.lower()])


def run(core: Core, web_root: Path, announce=None, max_body: int | None = None) -> int:
    """Serve until interrupted, or until the process named by PDFMD_SERVE_PARENT is gone (POSIX). `announce(info)` is called once with
    `{api, url, port, token, root}`, for an unsaved text also `folder` (default: one JSON line on stdout); `max_body` is the largest request body in bytes (None: no limit; 0: no body is taken)."""
    token = secrets.token_urlsafe(24)
    server = Server(core, web_root, token, max_body)
    port = server.server_address[1]
    info = {"api": API_VERSION, "url": f"http://127.0.0.1:{port}/?t={token}", "port": port, "token": token, "root": core.display(core.root),
            **({"folder": str(core.root)} if core.unsaved else {})}        # an unsaved text: whoever started the server has to know its folder
    # A server that is told to end must end its build too, which has a process group of its own: the signals become the way out that Ctrl-C is
    # (once: a second signal must not interrupt the way out, or the build would stay).
    ending = threading.Event()

    def told_to_end(number, frame):
        if not ending.is_set():
            ending.set()
            raise KeyboardInterrupt

    kept = {}
    if threading.current_thread() is threading.main_thread():
        kept = {number: signal.signal(number, told_to_end) for name in ("SIGINT", "SIGTERM", "SIGHUP")
                if (number := getattr(signal, name, None)) and signal.getsignal(number) != signal.SIG_IGN}      # `nohup` ignores SIGHUP: so it stays
        if signal.SIGINT not in kept:
            # A server started in the background by a script ignores Ctrl-C, and its builds would inherit that and could not be interrupted.
            # With a handler that does nothing it still ignores it, and a program it starts does not (a handler is not inherited).
            kept[signal.SIGINT] = signal.signal(signal.SIGINT, lambda number, frame: None)
    try:
        if announce is None:                    # said when the way out is ready: whoever reads it may end the server at once
            print(json.dumps(info), flush=True)
        else:
            announce(info)
        server.serve_forever(poll_interval=0.2)
    except (KeyboardInterrupt, ParentGone):
        pass
    finally:
        ending.set()
        core.close()
        server.server_close()
        for number, handler in kept.items():
            signal.signal(number, handler)
    return 0
