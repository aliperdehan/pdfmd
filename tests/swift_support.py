"""Compiling Swift in a test. The compiler starts `swift-frontend` processes of its own, so it runs in a process group that is ended
as a whole when it takes too long or the test is interrupted: `subprocess.run(timeout=...)` ends only the compiler and leaves them."""
from __future__ import annotations

import os
import signal
import subprocess

# Seconds one compilation may take before it counts as hung. A busy machine needs far more than an idle one (a few seconds to a minute).
LIMIT_VARIABLE = "PDFMD_TEST_SWIFT_TIMEOUT"
DEFAULT_LIMIT = 600.0


def limit() -> float:
    try:
        value = float(os.environ.get(LIMIT_VARIABLE, ""))
    except ValueError:
        return DEFAULT_LIMIT
    return value if 0 < value < float("inf") else DEFAULT_LIMIT


def run_group(command, *, env=None) -> str:
    """Run ``command`` in a process group of its own and return its output. AssertionError when it fails or reaches the limit."""
    seconds = limit()
    process = subprocess.Popen([str(word) for word in command], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                               stderr=subprocess.STDOUT, encoding="utf-8", errors="replace", env=env, start_new_session=True)
    try:
        output, _ = process.communicate(timeout=seconds)
    except BaseException as error:
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except (ProcessLookupError, PermissionError):
            process.kill()
        output, _ = process.communicate()
        if isinstance(error, subprocess.TimeoutExpired):
            raise AssertionError(f"{command[0]} did not finish in {seconds:g} s ({LIMIT_VARIABLE} sets the limit)\n{output}") from None
        raise
    if process.returncode:
        raise AssertionError(f"{command[0]} failed with status {process.returncode}\n{output}")
    return output


def compile_swift(root, *sources, output=None, env=None) -> None:
    """Compile ``sources`` (by default ``root``/main.swift) to ``output`` (``root``/test), with the module cache in ``root``."""
    run_group(["swiftc", "-module-cache-path", root / "modules", *(sources or [root / "main.swift"]), "-o", output or root / "test"], env=env)
