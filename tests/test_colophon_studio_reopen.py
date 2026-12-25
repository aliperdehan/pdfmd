"""A newly created preview pane needs content even after an earlier render."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import isolation_support  # noqa: E402,F401
ROOT = Path(__file__).resolve().parents[1]


@unittest.skipUnless(sys.platform == 'darwin' and shutil.which('swiftc'), 'Colophon is a Mac app: this check compiles Swift against macOS frameworks')
class StudioReopen(unittest.TestCase):
    def test_preview_cache_close_refuses_a_late_render(self):
        from test_colophon_lost_edits import swift

        source = (ROOT / 'gui/mac/Sources/Studio/PreviewCache.swift').read_text(encoding='utf-8')
        swift(self, source + r'''
let cache = PreviewCache(), other = PreviewCache()
let bytes = Data("preview".utf8)
_ = try cache.write(bytes, named: "head.html")
_ = try other.write(bytes, named: "preview.html")
let ready = DispatchSemaphore(value: 0), done = DispatchSemaphore(value: 0)
DispatchQueue.global().async {
    ready.wait()
    if (try? cache.write(bytes, named: "preview.html")) != nil { exit(1) }
    done.signal()
}
cache.close()
ready.signal()
done.wait()
let fm = FileManager.default
exit(!fm.fileExists(atPath: cache.directory.path) && fm.fileExists(atPath: other.directory.path) ? 0 : 2)
''')

    def test_ruler_counts_a_crlf_or_stray_cr_as_one_break(self):
        source = (ROOT / 'gui/mac/Sources/Editor/LineNumbers.swift').read_text(encoding='utf-8')
        method = source[source.index('    private func newlines('):source.index('    /// The line number of the paragraph')]
        shim = r'''
import Foundation
struct Ruler {
    struct Stats { let lineBreak: unichar = 10 }
    let stats = Stats()
    func count(_ text: NSString, _ range: NSRange) -> Int { newlines(in: range, of: text) }
'''
        main = r'''
}
let ruler = Ruler()
let mixed = "a\r\nb\rc\nd\r\r\ne" as NSString
guard ruler.count(mixed, NSRange(location: 0, length: mixed.length)) == 5 else {
    print("mixed CRLF, CR and LF did not count five breaks"); exit(1)
}
let boundary = (String(repeating: "x", count: (1 << 16) - 1) + "\r\ny") as NSString
exit(ruler.count(boundary, NSRange(location: 0, length: boundary.length)) == 1 ? 0 : 2)
'''
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / 'main.swift').write_text(shim + method + main, encoding='utf-8')
            env = {**os.environ, 'CLANG_MODULE_CACHE_PATH': str(root / 'clang')}
            subprocess.run(['swiftc', '-module-cache-path', str(root / 'modules'), str(root / 'main.swift'), '-o', str(root / 'test')],
                           check=True, capture_output=True, env=env, timeout=120)
            result = subprocess.run([str(root / 'test')], capture_output=True, text=True, encoding="utf-8", timeout=10, env=env)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_fresh_pane_renders_after_an_earlier_preview(self):
        source = (ROOT / 'gui/mac/Sources/Studio/Studio.swift').read_text(encoding="utf-8")
        method = source[source.index('    private func applyMode()'):source.index('\n}', source.index('    private func applyMode()'))]
        shim = r'''
import Foundation
import Darwin
class HTML { var url: URL? }
class Pane {
    var html = HTML()
    var live: String?
    func showMode(_ pdf: Bool, hasPDF: Bool) {}
}
class StudioController {
    var pane: Pane? = Pane()
    var showsPDF = false
    var pdfURL: URL?
    var renders = 1
    var editedSinceRender = false
    var calls = 0
    func loadPDF() {}
    func render() { calls += 1; pane?.html.url = URL(fileURLWithPath: "/tmp/preview.html") }
    func apply() { applyMode() }
'''
        main = r'''
}
let studio = StudioController()
studio.apply()
if studio.calls != 1 { exit(1) }
studio.apply()
if studio.calls != 1 { exit(2) }
studio.pane = Pane()
studio.pane?.live = "the live page is there"
studio.apply()
exit(studio.calls == 1 ? 0 : 3)
'''
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / 'main.swift').write_text(shim + method + main, encoding="utf-8")
            env = os.environ.copy()
            env['CLANG_MODULE_CACHE_PATH'] = str(root / 'clang')
            subprocess.run(['swiftc', '-module-cache-path', str(root / 'modules'), str(root / 'main.swift'), '-o', str(root / 'test')], check=True, capture_output=True, env=env, timeout=120)
            result = subprocess.run([str(root / 'test')], capture_output=True, text=True, encoding="utf-8", timeout=10, env=env)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
