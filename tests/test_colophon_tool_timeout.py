"""Tool discovery must not leave an unresponsive child behind."""
import os
from pathlib import Path
import select
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import isolation_support  # noqa: E402,F401
from colophon_timeout_support import converter_run, write_converter
ROOT = Path(__file__).resolve().parents[1]


@unittest.skipIf(os.name == "nt", "requires POSIX process groups")
class ConverterCleanup(unittest.TestCase):
    def test_interruption_stops_the_converter_in_its_own_group(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            tool, settings = write_converter(root, "fake", "timeout")
            command = [sys.executable, "-c", "import subprocess, sys; subprocess.run([sys.argv[1]])", str(tool)]
            with self.assertRaises(KeyboardInterrupt):
                with converter_run(command, root, {**os.environ, **settings}, stdout=subprocess.PIPE) as process:
                    # Duplicate the pipe to check EOF after the managed launcher closes its copy.
                    pipe = os.fdopen(os.dup(process.stdout.fileno()), "rb")
                    self.addCleanup(pipe.close)
                    deadline = time.monotonic() + 5
                    while not (root / "pid").exists() and time.monotonic() < deadline:
                        time.sleep(0.01)
                    converter = int((root / "pid").read_text(encoding="utf-8"))
                    self.assertNotEqual(converter, process.pid)
                    self.assertEqual(os.getpgid(converter), converter)
                    raise KeyboardInterrupt
            self.assertTrue(select.select([pipe], [], [], 2)[0], "the converter still holds the pipe open")
            self.assertEqual(pipe.read(1), b"")


@unittest.skipUnless(sys.platform == 'darwin' and shutil.which('swiftc'), 'Colophon is a Mac app: this check compiles Swift against macOS frameworks')
class ToolTimeout(unittest.TestCase):
    def test_timeout_kills_a_child_ignoring_term(self):
        source = (ROOT / 'gui/mac/Sources/App/PdfmdTool.swift').read_text(encoding="utf-8")
        function = source[source.index('    static func run(_ script:'):source.rindex('\n}')]
        build = (ROOT / 'gui/mac/Sources/Editor/Build.swift').read_text(encoding="utf-8")
        build = build[build.index('enum PdfmdBuild {'):build.index('/// The build log:')]
        stub = 'enum Settings { struct Item { let key: String; let value: Double }; static let items = [Item(key: "buildStopGrace", value: 0.3)]; static func number(_ key: String) -> Double { 0.3 } }\n'
        main = r'''
let script = #"exec "$PDFMD_FAKE_CONVERTER""#
_ = Tool.run(script, command: CommandLine.arguments[1], interactive: false, timeout: 2.0)
Thread.sleep(forTimeInterval: 0.7)
let contents = (try? String(contentsOfFile: CommandLine.arguments[1], encoding: .utf8)) ?? ""
let pid = pid_t(contents.trimmingCharacters(in: .whitespacesAndNewlines)) ?? 0
if pid <= 0 { exit(2) }
exit(kill(pid, 0) == -1 && errno == ESRCH ? 0 : 1)
'''
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / 'main.swift').write_text('import Foundation\nimport Darwin\n' + stub + (ROOT / 'gui/mac/Sources/Editor/BuildWatcher.swift').read_text(encoding="utf-8") + build + 'enum Tool {\n' + function + '\n}\n' + main, encoding="utf-8")
            _, settings = write_converter(root, 'fake-tool', 'timeout')
            env = {**os.environ, **settings, 'CLANG_MODULE_CACHE_PATH': str(root / 'clang'),
                   'HOME': str(root), 'ZDOTDIR': str(root)}
            subprocess.run(['swiftc', '-module-cache-path', str(root / 'modules'), str(root / 'main.swift'), '-o', str(root / 'test')], check=True, capture_output=True, env=env, timeout=120)
            with (root / 'output').open('w+', encoding="utf-8") as output:
                with converter_run([str(root / 'test'), str(root / 'pid')], root, env, stdout=output, stderr=output) as process:
                    status = process.wait(timeout=12)
                    output.seek(0)
                    self.assertEqual(status, 0, output.read())
