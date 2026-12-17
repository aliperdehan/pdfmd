"""Discovery retains the shell's actual alias value and quoting."""
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import isolation_support  # noqa: E402,F401
ROOT = Path(__file__).resolve().parents[1]


@unittest.skipUnless(sys.platform == 'darwin' and shutil.which('swiftc'), 'Colophon is a Mac app: this check compiles Swift against macOS frameworks')
class Alias(unittest.TestCase):
    def test_alias_with_quoted_path_is_discovered_and_runs(self):
        tool = (ROOT / 'gui/mac/Sources/App/PdfmdTool.swift').read_text(encoding="utf-8")
        build = (ROOT / 'gui/mac/Sources/Editor/Build.swift').read_text(encoding="utf-8")
        build = build[build.index('enum PdfmdBuild {'):build.index('/// The build log:')]
        words = (ROOT / 'gui/mac/Sources/Studio/Studio.swift').read_text(encoding='utf-8')
        words = words[words.index('func shellWords('):words.index('/// Markdown to a web page')]
        stub = '''let appVersion = "0.9.0"
enum Settings {
    struct Item { let key: String; let value: Double }
    static let items = [Item(key: "buildStopGrace", value: 0.3)]
    static func number(_ key: String) -> Double { 0.3 }
    static func string(_ key: String) -> String { CommandLine.arguments[1] }
}\n'''
        main = '''\nlet candidates = PdfmdTool.candidates(timeout: 5)
if let alias = candidates.first { print(alias.command); print(PdfmdTool.probe(alias.command, timeout: 5) ?? "no version") } else { exit(1) }
print(PdfmdTool.aboutHead())
'''
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            script = root / 'My Docs' / 'pdfmd.py'
            script.parent.mkdir()
            script.write_text('print("pdfmd 9.8.7")', encoding="utf-8")
            version = script.parent / 'gui' / 'mac' / 'Sources' / 'Settings' / 'Settings.swift'
            version.parent.mkdir(parents=True)
            version.write_text('let appVersion = "0.10.0"\n', encoding='utf-8')
            command = shlex.quote(sys.executable) + ' ' + shlex.quote(str(script))
            (root / '.zshrc').write_text(
                "print -r -- 'pdfmd=wrong' '/other/bin/pdfmd'\n"
                'alias pdfmd=' + shlex.quote(command) + '\n', encoding="utf-8"
            )
            (root / '.zshenv').write_text("print -r -- 'shell startup 8.8.8'\n", encoding="utf-8")
            (root / 'main.swift').write_text('import Foundation\nimport Darwin\n' + stub + words + (ROOT / 'gui/mac/Sources/Editor/BuildWatcher.swift').read_text(encoding="utf-8") + build + tool + main, encoding="utf-8")
            env = os.environ.copy()
            env.update(CLANG_MODULE_CACHE_PATH=str(root / 'clang'), HOME=str(root), ZDOTDIR=str(root), COLOPHON_DOMAIN='test')
            subprocess.run(['swiftc', '-module-cache-path', str(root / 'modules'), str(root / 'main.swift'), '-o', str(root / 'test')], check=True, capture_output=True, env=env, timeout=120)
            result = subprocess.run([str(root / 'test'), command], capture_output=True, text=True, encoding="utf-8", timeout=20, env=env, stdin=subprocess.DEVNULL)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stdout.splitlines(), [command, '9.8.7', 'pdfmd 9.8.7',
                                                          'Newer Colophon in this checkout (0.10.0).'])
