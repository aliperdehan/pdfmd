"""Python stand-ins and process cleanup for the headless Swift timeout tests."""

import os
import signal
import subprocess
import sys
from contextlib import contextmanager


_CONVERTER = """\
import os
import signal
import sys
from pathlib import Path

if os.environ["PDFMD_FAKE_MODE"] == "success":
    Path(sys.argv[-1]).write_text("<svg/>", encoding="utf-8")
    raise SystemExit(0)

signal.signal(signal.SIGTERM, signal.SIG_IGN)
signal.alarm(12)
if os.getpgrp() != os.getpid():
    os.setpgrp()
pid_file = Path(os.environ["CONVERTER_PID"])
pending = pid_file.with_suffix(".pending")
pending.write_text(str(os.getpid()), encoding="utf-8")
pending.replace(pid_file)
if not pid_file.with_suffix(".cancelled").exists():
    signal.pause()
"""

_LAUNCHER = """\
#!/bin/sh
exec "$PDFMD_FAKE_PYTHON" "$PDFMD_FAKE_SCRIPT" "$@"
"""


def write_converter(root, name, mode):
    tool = root / name
    tool.write_text(_LAUNCHER, encoding="utf-8")
    tool.chmod(0o755)
    script = root / "converter.py"
    script.write_text(_CONVERTER, encoding="utf-8")
    return tool, {
        "PDFMD_FAKE_CONVERTER": str(tool), "PDFMD_FAKE_PYTHON": sys.executable,
        "PDFMD_FAKE_SCRIPT": str(script), "PDFMD_FAKE_MODE": mode,
        "CONVERTER_PID": str(root / "pid"),
    }


def kill_group(group):
    try:
        os.killpg(group, signal.SIGKILL)
    except ProcessLookupError:
        pass


@contextmanager
def converter_run(command, root, env, **streams):
    with subprocess.Popen(command, stdin=subprocess.DEVNULL, env=env, start_new_session=True, **streams) as process:
        try:
            yield process
        finally:
            # Close the readiness race: a converter which has yet to publish its group sees
            # cancellation itself. The alarm also bounds its lifetime if Python cannot unwind.
            (root / "pid.cancelled").touch()
            kill_group(process.pid)
            try:
                group = int((root / "pid").read_text(encoding="utf-8"))
            except FileNotFoundError:
                pass
            else:
                kill_group(group)
