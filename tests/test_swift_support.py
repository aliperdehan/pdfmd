"""The compiler helper of the Swift tests: a hung compiler is ended with every process it started."""
from __future__ import annotations

import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))  # tests/, for isolation_support
import isolation_support  # noqa: E402,F401  (the run's own cache, config and data folders: never the real ones)
import swift_support  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
PARENT = ("import subprocess, sys, time\n"
          "child = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)'])\n"
          "open(sys.argv[1], 'w', encoding='utf-8').write(str(child.pid))\n"
          "print('compiling', flush=True)\n"
          "time.sleep(60)\n")


def alive(pid):
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    return True


class Limit(unittest.TestCase):
    def test_the_limit_comes_from_the_environment(self):
        for value, wanted in (("", 600.0), ("30", 30.0), ("0.5", 0.5), ("0", 600.0), ("-1", 600.0), ("soon", 600.0), ("nan", 600.0)):
            with self.subTest(value=value), mock.patch.dict(os.environ, {swift_support.LIMIT_VARIABLE: value}):
                self.assertEqual(swift_support.limit(), wanted)

    def test_no_test_calls_the_compiler_itself(self):
        found = [path.name for path in (ROOT / "tests").glob("test_*.py")
                 if "['swiftc'" in path.read_text(encoding="utf-8") and path.name != Path(__file__).name]
        self.assertEqual(found, [])


@unittest.skipUnless(os.name == "posix", "process groups")
class Group(unittest.TestCase):
    def test_the_limit_ends_the_whole_group(self):
        with tempfile.TemporaryDirectory() as folder, mock.patch.dict(os.environ, {swift_support.LIMIT_VARIABLE: "3"}):
            told = Path(folder) / "pid"
            started = time.monotonic()
            with self.assertRaisesRegex(AssertionError, r"did not finish in 3 s \(PDFMD_TEST_SWIFT_TIMEOUT sets the limit\)\ncompiling"):
                swift_support.run_group([sys.executable, "-c", PARENT, told])
            self.assertLess(time.monotonic() - started, 40)
            child = int(told.read_text(encoding="utf-8"))
            deadline = time.monotonic() + 10
            while alive(child) and time.monotonic() < deadline:       # the system still has to reap it
                time.sleep(0.05)
            self.assertFalse(alive(child))

    def test_a_failure_shows_what_the_compiler_said(self):
        with self.assertRaisesRegex(AssertionError, "status 3\nbad line"):
            swift_support.run_group([sys.executable, "-c", "import sys; print('bad line'); sys.exit(3)"])
        self.assertEqual(swift_support.run_group([sys.executable, "-c", "print('fine')"]), "fine\n")


if __name__ == "__main__":
    unittest.main()
