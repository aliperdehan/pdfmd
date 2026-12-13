"""v3.33.188b: the scheduling and bookkeeping of `scripts/test_parallel.py`, without running a test module."""

from __future__ import annotations

import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # tests/, for isolation_support
import isolation_support  # noqa: E402,F401  (the run's own cache, config and data folders: never the real ones)

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import test_parallel  # noqa: E402


class Schedule(unittest.TestCase):
    def test_slowest_first_and_serial_apart(self):
        parallel, serial = test_parallel.schedule(["test_a", "test_b", "test_c", "test_d"],
                                                  {"test_a": 1.0, "test_b": 50.0, "test_c": 9.0, "test_d": 99.0},
                                                  {"test_c*": "needs the whole machine"})
        self.assertEqual(parallel, ["test_d", "test_b", "test_a"])
        self.assertEqual(serial, ["test_c"])

    def test_the_colophon_group_runs_alone(self):
        parallel, serial = test_parallel.schedule(["test_colophon_alias", "test_tables", "test_colophon_x"], {})
        self.assertEqual((parallel, sorted(serial)), (["test_tables"], ["test_colophon_alias", "test_colophon_x"]))

    def test_without_timings_a_bigger_file_goes_first(self):
        names = ["test_tables", "test_00_environment"]
        sizes = {n: (ROOT / "tests" / f"{n}.py").stat().st_size for n in names}
        first = max(names, key=sizes.get)
        self.assertEqual(test_parallel.schedule(names, {}, {})[0][0], first)

    def test_serial_modules_exist(self):
        import fnmatch
        every = {path.stem for path in (ROOT / "tests").glob("test_*.py")}
        for pattern in test_parallel.SERIAL:
            self.assertTrue(fnmatch.filter(every, pattern), pattern)
        for name, reason in test_parallel.SERIAL.items():
            self.assertTrue(reason.strip(), name)


class Selection(unittest.TestCase):
    def test_patterns(self):
        self.assertEqual(test_parallel.modules(["test_tables"]), ["test_tables"])
        self.assertEqual(test_parallel.modules(["tests/test_tables.py"]), ["test_tables"])
        kits = test_parallel.modules(["test_kit_*"])
        self.assertTrue(kits and all(k.startswith("test_kit_") for k in kits))
        self.assertIn("test_tables", test_parallel.modules([]))

    def test_unknown_pattern_ends_the_run(self):
        with self.assertRaises(SystemExit):
            test_parallel.modules(["test_no_such_module_at_all"])


class Counts(unittest.TestCase):
    def test_parse(self):
        self.assertEqual(test_parallel.parse("..\nRan 12 tests in 0.5s\n\nOK (skipped=3)\n"),
                         {"tests": 12, "failures": 0, "errors": 0, "skipped": 3})
        self.assertEqual(test_parallel.parse("Ran 1 test in 0.1s\n\nFAILED (failures=2, errors=1, skipped=4)\n"),
                         {"tests": 1, "failures": 2, "errors": 1, "skipped": 4})
        self.assertEqual(test_parallel.parse("crash")["tests"], 0)


class State(unittest.TestCase):
    def test_failed_only_uses_the_last_result_for_this_checkout(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            env = {**os.environ, "TMPDIR": folder, "TEMP": folder, "TMP": folder}
            scripts = []
            for name, passes in (("one", False), ("two", True)):
                checkout = root / name
                (checkout / "scripts").mkdir(parents=True)
                (checkout / "tests").mkdir()
                (checkout / "tests" / "isolation_support.py").write_text("REAL = []\n", encoding="utf-8")
                (checkout / "tests" / "test_probe.py").write_text(
                    f"import unittest\nclass Probe(unittest.TestCase):\n"
                    f"    def test_probe(self):\n        self.assertTrue({passes!r})\n",
                    encoding="utf-8")
                script = checkout / "scripts" / "test_parallel.py"
                shutil.copyfile(ROOT / "scripts" / script.name, script)
                scripts.append(script)

            def run(script, *options):
                return subprocess.run([sys.executable, str(script), "-j", "1", *options, "test_probe"],
                                      cwd=root, env=env, capture_output=True, text=True, encoding="utf-8")

            one, two = scripts
            failed = run(one)
            self.assertEqual(failed.returncode, 1, failed.stdout + failed.stderr)
            self.assertIn("FAILED MODULE test_probe", failed.stdout)
            passed = run(two)
            self.assertEqual(passed.returncode, 0, passed.stdout + passed.stderr)
            self.assertIn("1 tests in 1 modules", passed.stdout)

            retry_passed = run(two, "--failed-only")
            self.assertEqual(retry_passed.returncode, 0, retry_passed.stdout + retry_passed.stderr)
            self.assertIn("no module failed last time", retry_passed.stdout)
            retry_failed = run(one, "--failed-only")
            self.assertEqual(retry_failed.returncode, 1, retry_failed.stdout + retry_failed.stderr)
            self.assertIn("FAILED MODULE test_probe", retry_failed.stdout)


class Environment(unittest.TestCase):
    def test_worker_folders_are_private(self):
        import tempfile
        with tempfile.TemporaryDirectory() as folder:
            one = test_parallel.worker_env(Path(folder), "w0", False)
            two = test_parallel.worker_env(Path(folder), "w1", False)
            for key in ("XDG_CONFIG_HOME", "XDG_CACHE_HOME", "XDG_DATA_HOME", "TMPDIR"):
                self.assertNotEqual(one[key], two[key])
                self.assertTrue(one[key].startswith(folder))
            self.assertEqual(one["PDFMD_NO_PROMPT"], "1")

    def test_worker_config_defaults_off_and_preserves_caller_value(self):
        with tempfile.TemporaryDirectory() as folder:
            for value in (None, "off", "", str(Path(folder) / "config.yaml")):
                with self.subTest(value=value), patch.dict(os.environ):
                    os.environ.pop("PDFMD_CONFIG", None)
                    if value is not None:
                        os.environ["PDFMD_CONFIG"] = value
                    env = test_parallel.worker_env(Path(folder), "w0", False)
                    self.assertEqual(env["PDFMD_CONFIG"], "off" if value is None else value)


# The runner kills at once (SIGKILL, no grace period). A runner that does not stop fails after STOP_WITHIN seconds,
# and a detached child that is not killed marks itself after SURVIVAL_DELAY.
STOP_WITHIN = 20
SURVIVAL_DELAY = 8
# A shell runs a background job (`cmd &`) with SIGINT ignored, and a child inherits that: Python then installs no
# KeyboardInterrupt handler and the runner under test never hears the interrupt. It asks for the default itself.
RESTORE_SIGINT = "import signal; signal.signal(signal.SIGINT, signal.default_int_handler); "


def alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    try:                                   # a killed child the system has not reaped yet is not alive
        done, _ = os.waitpid(pid, os.WNOHANG)
        return done == 0
    except ChildProcessError:
        return subprocess.run(["ps", "-o", "stat=", "-p", str(pid)], capture_output=True, text=True, encoding="utf-8").stdout.strip()[:1] not in ("Z", "")


@unittest.skipIf(os.name == "nt", "SIGINT delivery differs on Windows")
class Interrupt(unittest.TestCase):
    def test_interrupt_stops_blocked_worker(self):
        with tempfile.TemporaryDirectory() as folder:
            base = Path(folder)
            (base / "tests").mkdir()
            marker = base / "started"
            (base / "tests" / "test_blocked.py").write_text(
                "import os, time, unittest\nfrom pathlib import Path\n"
                f"class Blocked(unittest.TestCase):\n def test_wait(self):\n  Path({str(marker)!r}).write_text(str(os.getpid()))\n  time.sleep(60)\n", encoding="utf-8")
            code = (RESTORE_SIGINT + "import sys; from pathlib import Path; "
                    f"sys.path.insert(0, {str(ROOT / 'scripts')!r}); import test_parallel as r; "
                    f"r.ROOT=Path({folder!r}); r.TESTS=r.ROOT/'tests'; r.STATE=r.ROOT/'state'; "
                    "r.real_folders=lambda: []; sys.exit(r.main(['-j', '1']))")
            env = {**os.environ, "TMPDIR": folder, "XDG_CONFIG_HOME": folder, "XDG_CACHE_HOME": folder,
                   "XDG_DATA_HOME": folder, "PDFMD_CONFIG": "", "PDFMD_NO_PROMPT": "1"}
            proc = subprocess.Popen([sys.executable, "-c", code], env=env, stdin=subprocess.DEVNULL,
                                    stdout=subprocess.PIPE, stderr=subprocess.PIPE, start_new_session=True)
            try:
                deadline = time.monotonic() + 10
                while not marker.exists() and proc.poll() is None and time.monotonic() < deadline:
                    time.sleep(0.02)
                self.assertTrue(marker.exists(), "worker did not start")
                proc.send_signal(signal.SIGINT)
                try:
                    _, stderr = proc.communicate(timeout=STOP_WITHIN)
                except subprocess.TimeoutExpired:
                    self.fail("runner did not stop the blocked worker promptly")
                self.assertEqual(proc.returncode, 130, stderr.decode())
            finally:
                if proc.poll() is None:
                    if marker.exists():
                        try:
                            os.kill(int(marker.read_text(encoding="utf-8")), signal.SIGKILL)
                        except ProcessLookupError:
                            pass
                    os.killpg(proc.pid, signal.SIGKILL)
                    proc.communicate()


    def test_interrupt_stops_detached_descendant(self):
        with tempfile.TemporaryDirectory() as folder:
            base = Path(folder)
            (base / "tests").mkdir()
            marker, survived = base / "pids", base / "survived"
            (base / "tests" / "test_detached.py").write_text(
                "import os, subprocess, sys, time, unittest\nfrom pathlib import Path\n"
                f"class Detached(unittest.TestCase):\n def test_wait(self):\n"
                f"  child = subprocess.Popen([sys.executable, '-c', {('import time; from pathlib import Path; time.sleep(' + str(SURVIVAL_DELAY) + '); Path(' + repr(str(survived)) + ').touch(); time.sleep(60)')!r}], start_new_session=True)\n"
                f"  Path({str(marker)!r}).write_text(str(os.getpid()) + ' ' + str(child.pid))\n"
                "  time.sleep(60)\n", encoding="utf-8")
            # This sandbox may deny ps; supply its process snapshot while using real processes and signals.
            code = (RESTORE_SIGINT + "import sys, subprocess; from pathlib import Path; "
                    f"sys.path.insert(0, {str(ROOT / 'scripts')!r}); import test_parallel as r; "
                    f"r.ROOT=Path({folder!r}); r.TESTS=r.ROOT/'tests'; r.STATE=r.ROOT/'state'; "
                    "r.real_folders=lambda: []; "
                    f"p=Path({str(marker)!r}); "
                    "r.subprocess.run=lambda *a, **k: subprocess.CompletedProcess(a[0], 0, "
                    "'{} {}\\n'.format(p.read_text().split()[1], p.read_text().split()[0])); "
                    "sys.exit(r.main(['-j', '1']))")
            env = {**os.environ, "TMPDIR": folder, "XDG_CONFIG_HOME": folder, "XDG_CACHE_HOME": folder,
                   "XDG_DATA_HOME": folder, "PDFMD_CONFIG": "", "PDFMD_NO_PROMPT": "1"}
            proc = subprocess.Popen([sys.executable, "-c", code], env=env, stdin=subprocess.DEVNULL,
                                    stdout=subprocess.PIPE, stderr=subprocess.PIPE, start_new_session=True)
            pids = []
            try:
                deadline = time.monotonic() + 10
                while not marker.exists() and proc.poll() is None and time.monotonic() < deadline:
                    time.sleep(0.02)
                self.assertTrue(marker.exists(), "worker did not start")
                pids = [int(pid) for pid in marker.read_text(encoding="utf-8").split()]
                proc.send_signal(signal.SIGINT)
                _, stderr = proc.communicate(timeout=STOP_WITHIN)
                self.assertEqual(proc.returncode, 130, stderr.decode())
                deadline = time.monotonic() + SURVIVAL_DELAY - 1
                while alive(pids[1]) and time.monotonic() < deadline:
                    time.sleep(0.05)
                self.assertFalse(alive(pids[1]) or survived.exists(), "detached child survived interruption")
            finally:
                if proc.poll() is None:
                    os.killpg(proc.pid, signal.SIGKILL)
                    proc.communicate()
                if survived.exists() or proc.returncode != 130:
                    for pid in reversed(pids):
                        try:
                            os.kill(pid, signal.SIGKILL)
                        except ProcessLookupError:
                            pass


if __name__ == "__main__":
    unittest.main()
