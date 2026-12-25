"""One build of the studio: a pdfmd process whose lines can be followed while it runs and whose result record ends it.

`Job(command, ...)` starts the process in a group of its own; `stop()` interrupts it, as Ctrl-C would, and then kills whatever is left of it:
pandoc, LaTeX, a browser. The
process prints its progress on stderr and one JSON record on stdout (`pdfmd --json`). Every line of a job is kept until the next build
starts, so a client that comes late, or whose stream broke, reads on from where it was. No sockets here: `shell.py` writes `events()` out.
"""

from __future__ import annotations

import json
import os
import secrets
import signal
import subprocess
import threading
from collections.abc import Callable, Iterator
from pathlib import Path

# How long a build that was interrupted may tidy up (pdfmd removes its working files from the document's folder) before it is killed. A
# constant: the person who pressed Stop waits for it, and a build that needs longer is one that hangs.
STOP_GRACE_SECONDS = 2


class Job:
    def __init__(self, command: list[str], cwd: Path, locate: Callable[[object], str | None]):
        """`locate(path)` is the project's name of a file, or None for one outside it."""
        self.id = secrets.token_hex(8)
        self.lines: list[str] = []
        self.answer: dict | None = None             # what the `end` event carries; None while the build runs
        self.stopped = False
        self.changed = threading.Condition()
        self.locate = locate
        flags = {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP} if os.name == "nt" else {"start_new_session": True}
        self.process = subprocess.Popen(command, cwd=cwd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                        encoding="utf-8", errors="replace", env={**os.environ, "PDFMD_NO_PROMPT": "1"}, **flags)
        self.reader = threading.Thread(target=self._read_lines, daemon=True)
        self.reader.start()
        threading.Thread(target=self._finish, daemon=True).start()

    def _read_lines(self) -> None:
        with self.process.stderr as lines:
            for line in lines:
                with self.changed:
                    if not self.stopped:            # what a build says while it is being ended is noise
                        self.lines.append(line.rstrip("\r\n"))
                        self.changed.notify_all()

    def _finish(self) -> None:
        with self.process.stdout as output:
            printed = output.read()
        self.reader.join()
        self.process.wait()
        try:
            answer = self._answer(printed)
        except Exception:           # whatever the record looks like, the build has ended: a job that never does would refuse every later one
            answer = self._failed("build-failed", "The build did not return a receipt.")
        self._end(answer)

    def _end(self, answer: dict) -> None:
        """The first answer stays."""
        with self.changed:
            if self.answer is None:
                self.answer = self._stopped() if self.stopped else answer
            self.changed.notify_all()

    @staticmethod
    def _failed(ident: str, message: str) -> dict:
        return {"ok": False, "result": None, "error": {"id": ident, "message": message, "fix": None, "summary": message}, "pdf": None, "outputs": [], "place": None}

    def _stopped(self) -> dict:
        return {**self._failed("build-stopped", "The build was stopped."), "stopped": True}

    def _answer(self, printed: str) -> dict:
        record = json.loads(printed)
        error = record["error"]
        made = [(item.get("format"), name) for item in record.get("outputs", ()) if (name := self.locate(item["path"]))]      # those in the project
        pdf = next((name for kind, name in made if kind == "pdf"), None)
        # a failure is where the first located warning is; a build that another engine had to make says it in its notice
        place = next(({"file": name, "line": item["line"]} for item in (record.get("warnings", ()) if error else [record.get("notice") or {}])
                      if item.get("line") and item.get("source") and (name := self.locate(item["source"]))), None)
        return {"ok": error is None, "result": record, "error": error, "pdf": pdf, "outputs": [name for _, name in made], "place": place}

    @property
    def running(self) -> bool:
        return self.answer is None

    def stop(self) -> None:
        """End the build and everything it started. A build that has answered stays as it is; one whose process is gone while something it
        left behind still holds its pipes is ended too."""
        from pdfmd_base.process import descendants, end_process_tree

        with self.changed:
            if self.answer is not None or self.stopped:
                return
            self.stopped = True
        below = []
        if os.name != "nt" and self.process.poll() is None:
            below = descendants(self.process.pid)
            self.process.send_signal(signal.SIGINT)
            try:
                self.process.wait(STOP_GRACE_SECONDS)
            except subprocess.TimeoutExpired:
                pass
        end_process_tree(self.process, below)
        self._end(self._stopped())

    def events(self, after: int = -1) -> Iterator[tuple[int, str, object]]:
        """`(number, "line", text)` for each line past number `after`, as it comes, and one `(number, "end", answer)`."""
        number = after + 1
        while True:
            with self.changed:
                self.changed.wait_for(lambda number=number: number < len(self.lines) or self.answer is not None)
                ready, answer = self.lines[number:], self.answer
            for line in ready:
                yield number, "line", line
                number += 1
            if answer is not None:
                yield number, "end", answer
                return

    def state(self) -> dict:
        with self.changed:
            return {"job": self.id, "state": "running" if self.running else "ended", "lines": list(self.lines), **(self.answer or {})}
