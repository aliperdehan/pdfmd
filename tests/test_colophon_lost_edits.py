"""Headless regressions for Colophon's unsaved text protections."""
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


def swift(test, source):
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        (root / 'main.swift').write_text(source, encoding='utf-8')
        env = {**os.environ, 'CLANG_MODULE_CACHE_PATH': str(root / 'clang')}
        built = subprocess.run(['swiftc', '-module-cache-path', str(root / 'modules'), str(root / 'main.swift'), '-o', str(root / 'test')], capture_output=True, text=True, encoding="utf-8", env=env, stdin=subprocess.DEVNULL, timeout=120)
        test.assertEqual(built.returncode, 0, built.stdout + built.stderr)
        done = subprocess.run([str(root / 'test'), str(root)], capture_output=True, text=True, encoding="utf-8", env=env, stdin=subprocess.DEVNULL, timeout=30)
        test.assertEqual(done.returncode, 0, done.stdout + done.stderr)


@unittest.skipUnless(sys.platform == 'darwin' and shutil.which('swiftc'), 'Colophon needs Swift and macOS frameworks')
class LostEdits(unittest.TestCase):
    def test_only_fragment_jumps_bypass_the_dirty_check(self):
        source = (ROOT / 'gui/mac/Sources/Web/WebStudio.swift').read_text(encoding="utf-8")
        method = source[source.index('    func webView(_ webView: WKWebView, decidePolicyFor'):source.index('    /// The file of the project a link', source.index('    func webView(_ webView: WKWebView, decidePolicyFor'))]
        swift(self, r'''
import Foundation
import Darwin
enum Kind { case linkActivated, reload, other, formSubmitted }
enum WKNavigationActionPolicy { case allow, cancel }
class WKWebView { var url: URL? = URL(string: "http://localhost:8000/") }
class Frame { var isMainFrame = true }
class WKNavigationAction {
    var request: URLRequest
    var navigationType: Kind
    var targetFrame: Frame? = Frame()
    init(_ url: String, _ kind: Kind) { request = URLRequest(url: URL(string: url)!); navigationType = kind }
}
class NSWorkspace { static let shared = NSWorkspace(); func open(_ url: URL) {} }
enum NSSound { static func beep() {} }
class Studio {
    let web = WKWebView()
    var closed = false
    var replacement: (web: WKWebView, url: URL)?
    var pageURL: URL? = URL(string: "http://localhost:8000/")
    var folder: URL?
    var state: [String: Any] = [:]
    var checks = 0
    var answer = false
    func mayLeavePage() -> Bool { checks += 1; return answer }
    func openInPage(_ name: String) {}
    static func projectFile(for url: URL, folder: URL, current: String?) -> String? { nil }
''' + method + r'''
}
let studio = Studio(), web = studio.web
for kind: Kind in [.reload, .other, .linkActivated] {
    let before = studio.checks
    studio.webView(web, decidePolicyFor: WKNavigationAction("http://localhost:8000/", kind)) { if $0 != .cancel { exit(1) } }
    if studio.checks != before + 1 { exit(2) }
}
let before = studio.checks
studio.webView(web, decidePolicyFor: WKNavigationAction("http://localhost:8000/#section", .linkActivated)) { if $0 != .allow { exit(3) } }
if studio.checks != before { exit(4) }
web.url = URL(string: "http://localhost:8000/#section")
studio.webView(web, decidePolicyFor: WKNavigationAction("http://localhost:8000/#section", .other)) { if $0 != .cancel { exit(5) } }
studio.webView(web, decidePolicyFor: WKNavigationAction("http://localhost:8000/#changed", .reload)) { if $0 != .cancel { exit(6) } }
studio.webView(web, decidePolicyFor: WKNavigationAction("http://localhost:8000/#changed", .formSubmitted)) { if $0 != .cancel { exit(7) } }
studio.answer = true
studio.webView(web, decidePolicyFor: WKNavigationAction("http://localhost:8000/#section", .reload)) { if $0 != .allow { exit(8) } }
''')

    def test_unreadable_pop_file_is_not_replaced_but_missing_file_is_recreated(self):
        source = (ROOT / 'gui/mac/Sources/Pop/PopPanel.swift').read_text(encoding="utf-8")
        method = source[source.index('    func savePane(to file: URL)'):source.index('    private func keepPaneOverDisk')]
        swift(self, r'''
import Foundation
import Darwin
class Text { var string = "pane edits" }
class Pane {
    var preambleView = Text()
    var paneOnDisk: Data? = "old".data(using: .utf8)
    var status = ""
    var questions = 0
    func setStatus(_ message: String, error: Bool) { status = message }
    func keepPaneOverDisk(_ file: URL) -> Bool { questions += 1; return false }
''' + method + r'''
}
let file = URL(fileURLWithPath: CommandLine.arguments[1]).appendingPathComponent("preamble.tex")
try! "external".write(to: file, atomically: true, encoding: .utf8)
try! FileManager.default.setAttributes([.posixPermissions: 0], ofItemAtPath: file.path)
if (try? Data(contentsOf: file)) != nil { print("fixture is readable"); exit(9) }
let pane = Pane()
pane.savePane(to: file)
try! FileManager.default.setAttributes([.posixPermissions: 0o600], ofItemAtPath: file.path)
if try! String(contentsOf: file, encoding: .utf8) != "external" { exit(1) }
if pane.status.isEmpty || pane.paneOnDisk != "old".data(using: .utf8) { exit(2) }
if pane.preambleView.string != "pane edits" || pane.questions != 0 { exit(3) }
try! FileManager.default.removeItem(at: file)
pane.savePane(to: file)
if try! String(contentsOf: file, encoding: .utf8) != "pane edits" { exit(4) }
try! "changed again".write(to: file, atomically: true, encoding: .utf8)
pane.savePane(to: file)
if pane.questions != 1 || pane.preambleView.string != "changed again" { exit(5) }
''')

    def test_disk_changes_use_the_last_successful_read_or_write(self):
        source = (ROOT / 'gui/mac/Sources/Editor/EditorView.swift').read_text(encoding='utf-8')
        watcher = source[source.index('    private var watcher:'):source.index('    override class var readableTypes:')]
        reading = source[source.index('    override func read(from'):source.index('    override func showWindows()')]
        writing = source[source.index('    override func data(ofType typeName:'):source.index('    override func fileNameExtension(')]
        swift(self, r'''
import Foundation
import CryptoKit
import Darwin
enum Change { case changeCleared }
enum Answer { case alertFirstButtonReturn, alertSecondButtonReturn }
enum Settings { static func flag(_ key: String) -> Bool { true } }
class Text {
    var string = ""
    func selectedRange() -> NSRange { NSRange(location: 0, length: 0) }
    func setSelectedRange(_ range: NSRange) {}
}
class Parts { var textView = Text(); var highlighter: Highlighter? }
class Highlighter { func use(fileName: String?) {} }
class DiskWatcher {
    init(url: URL, onChange: @escaping () -> Void) {}
    func stop() {}
}
class Controller {
    var parts = Parts()
    var window: Int? = 1
    func load(_ text: String, document: EditorDocument) { parts.textView.string = text }
    func nameChanged() {}
    func currentString() -> String { parts.textView.string }
}
class NSAlert {
    static var respond: ((Answer) -> Void)?
    var messageText = "", informativeText = ""
    func addButton(withTitle: String) {}
    func beginSheetModal(for window: Int, completionHandler: @escaping (Answer) -> Void) { Self.respond = completionHandler }
    func runModal() -> Answer { fatalError("unexpected modal alert") }
}
class NSDocument {
    enum SaveOperationType { case saveOperation, saveAsOperation, saveToOperation, autosaveElsewhereOperation, autosaveInPlaceOperation, autosaveAsOperation }
    var fileURL: URL?
    var isDocumentEdited = false
    var fileModificationDate: Date?
    var fileType: String?
    var failReplacement = false
    var afterWrite: (() -> Void)?
    func presentedItemDidChange() {}
    func read(from url: URL, ofType typeName: String) throws {
        try read(from: Data(contentsOf: url), ofType: typeName)
    }
    func read(from data: Data, ofType typeName: String) throws { fatalError("missing override") }
    func data(ofType typeName: String) throws -> Data { fatalError("missing override") }
    func writeSafely(to url: URL, ofType typeName: String, for operation: SaveOperationType) throws {
        let draft = url.appendingPathExtension("draft")
        try data(ofType: typeName).write(to: draft)
        afterWrite?()
        if failReplacement { throw CocoaError(.fileWriteNoPermission) }
        try Data(contentsOf: draft).write(to: url, options: .atomic)
        try FileManager.default.removeItem(at: draft)
    }
    func updateChangeCount(_ change: Change) { isDocumentEdited = false }
    func revert(toContentsOf url: URL, ofType: String) throws { try read(from: url, ofType: ofType) }
    func presentError(_ error: Error) {}
    func presentError(_ error: Error, modalFor: Int, delegate: Any?, didPresent: Any?, contextInfo: Any?) {}
}
func detectLineEnding(_ data: Data) -> (name: String, unit: unichar) { ("LF", 10) }
class EditorDocument: NSDocument {
    static var diskChoice: Bool?
    static var quietErrors = true
    var controller: Controller? = Controller()
    var text = ""
    var encoding: String.Encoding = .utf8
    var lineEnding: (name: String, unit: unichar) = ("LF", 10)
    var notUTF8 = false
    var lastReloadError: Error?
    func tellNotUTF8() {}
    func edit(_ value: String) { controller!.parts.textView.string = value; isDocumentEdited = true }
''' + watcher + reading + writing + r'''
}
let fm = FileManager.default
let file = URL(fileURLWithPath: CommandLine.arguments[1]).appendingPathComponent("doc.md")
let type = "Markdown and text"
let doc = EditorDocument()

func write(_ text: String) throws {
    try Data(text.utf8).write(to: file, options: .atomic)
}
func touch() throws {
    try fm.setAttributes([.modificationDate: Date(timeIntervalSinceNow: 2)], ofItemAtPath: file.path)
    doc.diskChanged()
}
var failed = false
func check(_ condition: Bool, _ message: String) {
    if !condition { print(message); failed = true }
}
func answer(_ response: Answer) {
    let respond = NSAlert.respond
    NSAlert.respond = nil
    respond?(response)
}
func kept(_ text: String) -> Bool {
    doc.isDocumentEdited && doc.controller?.currentString() == text
}

try write("opened")
try doc.read(from: file, ofType: type)
doc.fileURL = file  // NSDocument can read before assigning the URL

doc.edit("edits after open")
try touch()
check(NSAlert.respond == nil && kept("edits after open"), "the original read did not record a baseline")
answer(.alertFirstButtonReturn)

doc.edit("before autosave")
doc.afterWrite = { doc.edit("after autosave") }
try doc.writeSafely(to: file, ofType: type, for: .autosaveInPlaceOperation)
doc.afterWrite = nil
doc.diskChanged()
check(NSAlert.respond == nil && kept("after autosave"), "the autosave was mistaken for an external rewrite")
answer(.alertFirstButtonReturn)
check(try String(contentsOf: file, encoding: .utf8) == "before autosave", "autosave did not write its snapshot")

try touch()
check(NSAlert.respond == nil && kept("after autosave"), "the mtime-only touch was mistaken for an external rewrite")
answer(.alertFirstButtonReturn)

doc.failReplacement = true
do {
    try doc.writeSafely(to: file, ofType: type, for: .saveOperation)
    check(false, "the failed save unexpectedly succeeded")
} catch {}
doc.failReplacement = false
try touch()
check(NSAlert.respond == nil && kept("after autosave"), "the saved bytes raised a conflict after a failed save")
answer(.alertFirstButtonReturn)
try fm.removeItem(at: file.appendingPathExtension("draft"))

try write("external change")  // same byte count as "before autosave"
doc.diskChanged()
check(NSAlert.respond != nil, "a genuine rewrite did not ask")
try fm.removeItem(at: file)
answer(.alertSecondButtonReturn)
check(kept("after autosave") && doc.lastReloadError != nil, "a failed load dropped the edits")
try write("second rewrite")
doc.diskChanged()
check(NSAlert.respond != nil, "a genuine rewrite after the failed reload did not ask")
answer(.alertSecondButtonReturn)
check(!doc.isDocumentEdited && doc.text == "second rewrite" && doc.lastReloadError == nil, "a successful reload did not load the file")
doc.edit("edits after reload")
try touch()
check(NSAlert.respond == nil && kept("edits after reload"), "the reload did not update the baseline")
answer(.alertFirstButtonReturn)

try write("keep my edits")
doc.diskChanged()
check(NSAlert.respond != nil, "the external version did not ask before Keep Mine")
answer(.alertFirstButtonReturn)
try touch()
check(NSAlert.respond == nil && kept("edits after reload"), "the acknowledged external version asked again")
answer(.alertFirstButtonReturn)
try write("second rewrite")
try touch()
check(NSAlert.respond == nil && kept("edits after reload"), "Keep Mine replaced the last-read baseline")
answer(.alertFirstButtonReturn)
try write("keep my edits")
doc.diskChanged()
check(NSAlert.respond != nil, "a fresh rewrite was mistaken for the earlier acknowledged version")
answer(.alertFirstButtonReturn)
let bom = Data([0xef, 0xbb, 0xbf])
try (bom + Data("text\r\n".utf8)).write(to: file)
try doc.revert(toContentsOf: file, ofType: type)
check(doc.text == "text\r\n", "UTF-8 BOM appeared in the buffer")
doc.edit("changed\r\n")
try doc.writeSafely(to: file, ofType: type, for: .saveOperation)
check(try Data(contentsOf: file) == bom + Data("changed\r\n".utf8), "UTF-8 BOM was lost on save")
try write("no BOM\r\n")
try doc.revert(toContentsOf: file, ofType: type)
try doc.writeSafely(to: file, ofType: type, for: .saveOperation)
check(try Data(contentsOf: file) == Data("no BOM\r\n".utf8), "revert kept an obsolete UTF-8 BOM")
if failed { exit(1) }
''')
