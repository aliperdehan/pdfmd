"""One build of the studio: a pdfmd process whose lines can be followed while it runs and whose result record ends it.

`Job(command, ...)` starts the process in a group of its own, so that `stop()` ends pandoc, LaTeX and whatever else it started too. The
process prints its progress on stderr and one JSON record on stdout (`pdfmd --json`). Every line of a job is kept until the next build
starts, so a client that comes late, or whose stream broke, reads on from where it was. No sockets here: `shell.py` writes `events()` out.
"""

from __future__ import annotations

import json
import os
import secrets
import subprocess
import threading
from collections.abc import Callable, Iterator
from pathlib import Path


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
                    self.lines.append(line.rstrip("\r\n"))
                    self.changed.notify_all()

    def _finish(self) -> None:
        with self.process.stdout as output:
            printed = output.read()
        self.reader.join()
        self.process.wait()
        answer = self._answer(printed)
        with self.changed:
            self.answer = answer
            self.changed.notify_all()

    def _answer(self, printed: str) -> dict:
        def failed(ident, message):
            return {"ok": False, "result": None, "error": {"id": ident, "message": message, "fix": None}, "pdf": None, "place": None}

        if self.stopped:
            return {**failed("build-stopped", "The build was stopped."), "stopped": True}
        try:
            record = json.loads(printed)
            error = record["error"]
        except (ValueError, KeyError, TypeError):
            return failed("build-failed", "The build did not return a receipt.")
        pdf = next((name for item in record.get("outputs", ()) if item.get("format") == "pdf" and (name := self.locate(item["path"]))), None)
        place = next(({"file": name, "line": item["line"]} for item in record.get("warnings", ())
                      if item.get("line") and item.get("source") and (name := self.locate(item["source"]))), None)
        return {"ok": error is None, "result": record, "error": error, "pdf": pdf, "place": place if error else None}

    @property
    def running(self) -> bool:
        return self.answer is None

    def stop(self) -> None:
        """End the build and everything it started. A build that has ended stays as it is."""
        from pdfmd_base.process import end_process_tree

        with self.changed:
            if self.answer is not None or self.process.poll() is not None:
                return
            self.stopped = True
        end_process_tree(self.process)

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
