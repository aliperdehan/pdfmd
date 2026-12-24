"""Run a converter with a time limit for its process group."""

import os
import signal
import subprocess
from contextvars import ContextVar


CARD_PATH = ContextVar("engine_card_path", default=None)
WRITER_CARD_PATH = "PDFMD_WRITER_CARD_PATH"


def engine_card_path() -> str:
    """PATH before a document's tool settings can prepend directories."""
    path = CARD_PATH.get()
    return os.environ.get("PATH", os.defpath) if path is None else path


def descendants(pid: int) -> list[int]:
    """The processes below `pid` (POSIX, as `ps` lists them): a browser or a diagram tool has a session of its own, which the signal to a
    group does not reach. Empty without `ps`."""
    try:
        listed = subprocess.run(["ps", "-A", "-o", "pid=,ppid="], capture_output=True, encoding="utf-8", errors="replace").stdout
    except OSError:
        return []
    children = {}
    for line in listed.splitlines():
        child, _, parent = line.strip().partition(" ")
        if child.isdigit() and parent.strip().isdigit():
            children.setdefault(int(parent), []).append(int(child))
    found, waiting = [], [pid]
    while waiting:
        below = children.pop(waiting.pop(), [])
        found += below
        waiting += below
    return found


def end_process_tree(process, known=()) -> None:
    """Kill a process that leads its own group (its own session on POSIX) with everything it started. `known`: descendants that were listed
    earlier, for a process that has ended since (what it left behind is no longer below it)."""
    if os.name == "nt":
        ended = subprocess.run(["taskkill", "/F", "/T", "/PID", str(process.pid)], capture_output=True)
        if ended.returncode:
            process.kill()
    else:
        below = {*known, *descendants(process.pid)}
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except OSError:
            process.kill()
        for pid in below:
            try:
                os.kill(pid, signal.SIGKILL)
            except OSError:
                pass


def run_process_tree(command, timeout, *, cwd=None, stdin=None, env=None):
    """Capture UTF-8 output. On timeout, stop the process tree before raising TimeoutExpired."""
    flags = {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP} if os.name == "nt" else {"start_new_session": True}
    process = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, encoding="utf-8",
                               errors="replace", cwd=cwd, stdin=stdin, env=env, **flags)
    try:
        out, err = process.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        end_process_tree(process)
        process.communicate()
        raise
    return subprocess.CompletedProcess(command, process.returncode, out, err)
