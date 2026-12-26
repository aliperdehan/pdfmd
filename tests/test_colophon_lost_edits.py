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
from swift_support import compile_swift  # noqa: E402
ROOT = Path(__file__).resolve().parents[1]


def swift(test, source, *files):
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        (root / 'main.swift').write_text(source, encoding='utf-8')
        env = {**os.environ, 'CLANG_MODULE_CACHE_PATH': str(root / 'clang')}
        compile_swift(root, root / 'main.swift', *files, env=env)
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
import UniformTypeIdentifiers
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
class NSWorkspace { static let shared = NSWorkspace(); func open(_ url: URL) {}; func activateFileViewerSelecting(_ files: [URL]) {} }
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

    def test_what_another_program_writes_is_merged_and_never_written_over(self):
        source = (ROOT / 'gui/mac/Sources/Editor/EditorView.swift').read_text(encoding='utf-8')
        watcher = source[source.index('    private var watcher:'):source.index('    // the system\'s names for the types')]
        # the answer to AppKit's own selectors needs the real NSDocument: `--smoke-outside` checks it
        start, end = watcher.index("    /// The answer that AppKit's selectors want"), watcher.index('    /// The user was asked about it and closes')
        watcher = watcher[:start] + watcher[end:]
        reading = source[source.index('    override func read(from'):source.index('    override func showWindows()')]
        writing = source[source.index('    override func save(to url: URL, ofType'):source.index('    override func fileNameExtension(')]
        swift(self, r'''
import Foundation
import CryptoKit
import Darwin
enum Answer { case alertFirstButtonReturn, alertSecondButtonReturn }
enum Settings {
    static var follow = true
    static func flag(_ key: String) -> Bool { follow }
    static func number(_ key: String) -> Double { 1 }
}
class Storage {
    let mutableString = NSMutableString()
    var length: Int { mutableString.length }
}
class Text {
    let textStorage: Storage? = Storage()
    var string: String { get { textStorage!.mutableString as String } set { textStorage!.mutableString.setString(newValue) } }
    func hasMarkedText() -> Bool { false }
    func selectedRange() -> NSRange { NSRange(location: 0, length: 0) }
    func setSelectedRange(_ range: NSRange) {}
}
class Parts { var textView = Text(); var highlighter: Highlighter? }
class Highlighter { func use(fileName: String?) {} }
class DiskWatcher {
    init(url: URL, onChange: @escaping () -> Void) {}
    func stop() {}
}
enum OutsideChanges { struct Waiting: Equatable { let old: [String], theirs: [String] } }
class Outside {
    var marks: [Merge.Mark] = []
    var waiting: [OutsideChanges.Waiting] { marks.filter { $0.kind == .both }.map { .init(old: $0.old, theirs: $0.theirs) } }
    func unseen(_ seen: [OutsideChanges.Waiting]) -> Bool { waiting.contains { !seen.contains($0) } }
}
class Bar { func refresh() {} }
class Side { var server: Bar? }
class Controller {
    var parts = Parts()
    var window: Int? = 1
    var outside = Outside()
    let statusBar = Bar(), sidebar = Side()
    var lost = false
    func sayLost() { lost = true }
    func endLost() -> Bool { defer { lost = false }; return lost }
    func load(_ text: String, document: EditorDocument) { parts.textView.string = text; outside.marks = [] }
    func take(_ r: Merge.Result, instead: String, document: EditorDocument) {
        parts.textView.string = r.text
        outside.marks = r.marks
        document.updateChangeCount(.changeDone)     // as AppKit does for an edit
    }
    func nameChanged() {}
    func showForm(_ document: EditorDocument) {}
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
    enum ChangeType { case changeDone, changeUndone, changeRedone, changeCleared }
    var fileURL: URL?
    var isDocumentEdited = false
    var fileModificationDate: Date?
    var fileType: String?
    var failReplacement = false
    var beforeWrite: (() -> Void)?, afterWrite: (() -> Void)?
    var writes = 0
    func presentedItemDidChange() {}
    func read(from url: URL, ofType typeName: String) throws {
        try read(from: Data(contentsOf: url), ofType: typeName)
    }
    func read(from data: Data, ofType typeName: String) throws { fatalError("missing override") }
    func data(ofType typeName: String) throws -> Data { fatalError("missing override") }
    func save(withDelegate delegate: Any?, didSave: Selector?, contextInfo: UnsafeMutableRawPointer?) {}
    func autosave(withImplicitCancellability cancellable: Bool, completionHandler: @escaping (Error?) -> Void) {
        save(to: fileURL!, ofType: "", for: .autosaveInPlaceOperation, completionHandler: completionHandler)
    }
    func save(to url: URL, ofType typeName: String, for operation: SaveOperationType, completionHandler: @escaping (Error?) -> Void) {
        let hook = beforeWrite
        beforeWrite = nil
        hook?()
        do { try writeSafely(to: url, ofType: typeName, for: operation) } catch { completionHandler(error); return }
        updateChangeCount(.changeCleared)
        completionHandler(nil)
    }
    func writeSafely(to url: URL, ofType typeName: String, for operation: SaveOperationType) throws {
        writes += 1
        let draft = url.appendingPathExtension("draft")
        try data(ofType: typeName).write(to: draft)
        afterWrite?()
        if failReplacement { throw CocoaError(.fileWriteNoPermission) }
        try Data(contentsOf: draft).write(to: url, options: .atomic)
        try FileManager.default.removeItem(at: draft)
    }
    func updateChangeCount(_ change: ChangeType) { isDocumentEdited = change != .changeCleared }
    func revert(toContentsOf url: URL, ofType: String) throws { try read(from: url, ofType: ofType) }
    func presentError(_ error: Error) {}
    func presentError(_ error: Error, modalFor: Int, delegate: Any?, didPresent: Any?, contextInfo: Any?) {}
}
func detectLineEnding(_ data: Data) -> (name: String, unit: unichar) { ("LF", 10) }
class EditorDocument: NSDocument {
    static var answer: String?
    static var quietErrors = true
    static let notUTF8Error = CocoaError(.fileWriteInapplicableStringEncoding)
    var controller: Controller? = Controller()
    var text = ""
    var encoding: String.Encoding = .utf8
    var lineEnding: (name: String, unit: unichar) = ("LF", 10)
    var notUTF8 = false, chosenEncoding: String.Encoding?, foreignBytes: Data?
    var nothingToSave: Bool { notUTF8 && !isDocumentEdited }
    var lastReloadError: Error?
    func tellNotUTF8() {}
    enum Lost { case write, drop, cancel }
    func tell(_ delegate: Any?, _ selector: Selector?, _ yes: Bool, _ context: UnsafeMutableRawPointer?) {}
    func askAboutLost(_ leave: String, _ done: @escaping (Lost) -> Void) { fatalError("unexpected question about a file that is gone") }
    func drop() {}
    func edit(_ value: String) { controller!.parts.textView.string = value; updateChangeCount(.changeDone) }
''' + watcher + reading + writing + r'''
}
let fm = FileManager.default
let file = URL(fileURLWithPath: CommandLine.arguments[1]).appendingPathComponent("doc.md")
let type = "Markdown and text"
let doc = EditorDocument()
var marks: [Merge.Mark] { doc.controller!.outside.marks }

func write(_ text: String) throws { try Data(text.utf8).write(to: file, options: .atomic) }
func onDisk() throws -> String { try String(contentsOf: file, encoding: .utf8) }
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
/// The window has this text and changes that are not saved, nothing is marked and nothing was asked.
func kept(_ text: String) -> Bool { NSAlert.respond == nil && marks.isEmpty && doc.isDocumentEdited && doc.controller?.currentString() == text }

try write("opened")
try doc.read(from: file, ofType: type)
doc.fileURL = file  // NSDocument can read before assigning the URL

doc.edit("edits after open")
try touch()
check(kept("edits after open"), "the original read did not record a baseline")
doc.edit("opened")
check(!doc.isDocumentEdited, "a text that is the file's again counts as edited")

doc.edit("before autosave")
doc.afterWrite = { doc.edit("after autosave") }
try doc.writeSafely(to: file, ofType: type, for: .autosaveInPlaceOperation)
doc.afterWrite = nil
doc.diskChanged()
check(kept("after autosave"), "the autosave was mistaken for an external rewrite")
check(try onDisk() == "before autosave", "autosave did not write its snapshot")
try touch()
check(kept("after autosave"), "the mtime-only touch was mistaken for an external rewrite")

doc.failReplacement = true
do {
    try doc.writeSafely(to: file, ofType: type, for: .saveOperation)
    check(false, "the failed save unexpectedly succeeded")
} catch {}
doc.failReplacement = false
try touch()
check(kept("after autosave"), "the saved bytes were merged after a failed save")
try fm.removeItem(at: file.appendingPathExtension("draft"))

// both changed the only line: the window's stays, the file's is kept beside it, and nothing is asked
try write("external change")  // same byte count as "before autosave"
doc.diskChanged()
check(doc.controller!.currentString() == "after autosave" && doc.isDocumentEdited && marks.map(\.theirs) == [["external change"]] && NSAlert.respond == nil, "a genuine rewrite was not kept beside the edits")
try fm.removeItem(at: file)
doc.diskChanged()
check(doc.controller!.currentString() == "after autosave" && marks.count == 1 && doc.controller!.lost, "a file that went away dropped the edits, or nothing said so")
let before = doc.writes, parked = marks
doc.controller!.outside.marks = []
var gone: Error?
doc.autosave(withImplicitCancellability: true) { gone = $0 }
check((gone as NSError?)?.code == NSUserCancelledError && doc.writes == before && !fm.fileExists(atPath: file.path), "autosave wrote a file that was deleted")
try write("external change")
doc.diskChanged()
check(!doc.controller!.lost, "a file that is back still counts as gone")
doc.controller!.outside.marks = parked
var refused: Error?
doc.autosave(withImplicitCancellability: true) { refused = $0 }
check((refused as NSError?)?.code == NSUserCancelledError && doc.writes == 2, "autosave wrote over lines that wait for an answer")
var done: Error?? = nil
doc.save(to: file, ofType: type, for: .saveOperation) { done = .some($0) }
check(done != nil && done! == nil && marks.map(\.theirs) == [["external change"]], "a save that was asked for failed or dropped the other lines")
check(try onDisk() == "after autosave", "a save that was asked for did not write the window's text")
doc.controller!.outside.marks = []

// other lines: both are in the text; also when the setting is off and only the save looks
try write("one\ntwo\nthree\n")
try doc.revert(toContentsOf: file, ofType: type)
doc.updateChangeCount(.changeCleared)
doc.edit("ONE\ntwo\nthree\n")
Settings.follow = false
try write("one\ntwo\nTHREE\n")
doc.diskChanged()
check(kept("ONE\ntwo\nthree\n"), "the setting that is off was not obeyed")
done = nil
doc.beforeWrite = { try! write("one\ntwo\nTHREE\nfour\n") }     // between the merge and the write
doc.save(to: file, ofType: type, for: .saveOperation) { done = .some($0) }
check(done != nil && done! == nil, "the save did not end")
check(try onDisk() == "ONE\ntwo\nTHREE\nfour\n", "a save lost a change of the file")
check(doc.controller!.currentString() == "ONE\ntwo\nTHREE\nfour\n" && marks.map(\.old) == [["three"]], "the window does not show what was saved")
Settings.follow = true

// a file that is no text any more: nothing to merge, so an edited window asks, once for each version
let noise = Data([0xff, 0xfe, 0x00, 0xd8]), other = Data([0xff, 0xfe, 0x01, 0xd8])
doc.edit("mine")
try noise.write(to: file)
doc.diskChanged()
check(NSAlert.respond != nil, "a file that is no text did not ask")
done = nil
doc.save(to: file, ofType: type, for: .saveOperation) { done = .some($0) }
check((done! as NSError?)?.code == NSUserCancelledError, "a save went on while the question was open")
check(try Data(contentsOf: file) == noise, "a save wrote over it before the answer")
answer(.alertFirstButtonReturn)
try touch()
check(NSAlert.respond == nil && doc.isDocumentEdited && doc.controller?.currentString() == "mine", "the kept version asked again")
try other.write(to: file)
doc.diskChanged()
check(NSAlert.respond != nil, "another version did not ask")
try fm.removeItem(at: file)
answer(.alertSecondButtonReturn)
check(doc.isDocumentEdited && doc.controller?.currentString() == "mine" && doc.lastReloadError != nil, "a failed load dropped the edits")
try other.write(to: file)
doc.diskChanged()
answer(.alertSecondButtonReturn)
check(!doc.isDocumentEdited && doc.notUTF8 && doc.lastReloadError == nil, "a load did not show the file")
try write("text again")
doc.diskChanged()
check(!doc.notUTF8 && doc.text == "text again" && NSAlert.respond == nil, "a file that is text again was not shown")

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
''', ROOT / 'gui/mac/Sources/Editor/Merge.swift')
