import Cocoa
import CryptoKit
import UniformTypeIdentifiers

struct EditorParts {
    let scroll: NSScrollView
    let textView: EditorTextView
    let highlighter: Highlighter?
}

/// The editor font: the `fontName` family at `fontSize`, or some points larger; the system monospaced font when that family is not installed.
func editorFont(larger: CGFloat = 0) -> NSFont {
    let size = max(1, CGFloat(Settings.number("fontSize")) + larger)
    let name = Settings.string("fontName")
    if let f = NSFontManager.shared.font(withFamily: name, traits: [], weight: 5, size: size), f.familyName == name { return f }
    if let f = NSFont(name: name, size: size) { return f }
    return NSFont.monospacedSystemFont(ofSize: size, weight: .regular)
}

/// Installed font families that are monospaced, for `--fonts`.
func monospacedFamilies() -> [String] {
    NSFontManager.shared.availableFontFamilies.filter { family in
        NSFontManager.shared.font(withFamily: family, traits: [], weight: 5, size: 13)?.isFixedPitch ?? false
    }
}

/// Says so when a text view goes back to TextKit 1.
private final class FallbackWatch: NSObject {
    static var key = 0
    @objc func fell() { FileHandle.standardError.write(Data("pdfmdedit: the text view fell back to TextKit 1\n".utf8)) }
}

/// One editor: an NSTextView on an explicit TextKit 1 stack (storage, layout manager, container), because
/// TextKit 1 has non-contiguous layout (only the lines near the screen are laid out) and layout-manager
/// temporary attributes; TextKit 2 (the system default, setting `textKit`) lays out only the viewport and
/// takes the colours as rendering attributes. The colouring supports both; the benchmark compares them.
func makeEditor(frame: NSRect, highlight: Bool, textKit2: Bool = Settings.int("textKit") == 2) -> EditorParts {
    let font = editorFont()
    let scroll = NSScrollView(frame: frame)
    let tv: EditorTextView
    if textKit2 {
        tv = EditorTextView(usingTextLayoutManager: true)
        tv.frame = NSRect(origin: .zero, size: frame.size)
    } else {
        let storage = NSTextStorage()
        let layout = LineLook.Layout()
        layout.allowsNonContiguousLayout = true
        storage.addLayoutManager(layout)
        let container = NSTextContainer(size: NSSize(width: frame.width, height: CGFloat.greatestFiniteMagnitude))
        layout.addTextContainer(container)
        tv = EditorTextView(frame: NSRect(origin: .zero, size: frame.size), textContainer: container)
    }
    scroll.documentView = tv
    scroll.hasVerticalScroller = true
    tv.minSize = NSSize(width: 0, height: frame.height)
    tv.maxSize = NSSize(width: CGFloat.greatestFiniteMagnitude, height: CGFloat.greatestFiniteMagnitude)
    tv.isVerticallyResizable = true
    scroll.autoresizingMask = [.width, .height]
    scroll.borderType = .noBorder

    tv.isRichText = false
    tv.importsGraphics = false
    tv.allowsUndo = true
    tv.usesFindBar = false          // the window has its own (`FindBar`)
    tv.font = font
    applyCanvas(tv, scroll)
    tv.look = LineLook(tv)
    tv.textContainerInset = textInset()
    tv.isAutomaticQuoteSubstitutionEnabled = false
    tv.isAutomaticDashSubstitutionEnabled = false
    tv.isAutomaticTextReplacementEnabled = false
    tv.isAutomaticSpellingCorrectionEnabled = false
    tv.isAutomaticLinkDetectionEnabled = false
    tv.isAutomaticDataDetectionEnabled = false
    tv.smartInsertDeleteEnabled = false
    tv.isContinuousSpellCheckingEnabled = Settings.flag("spellCheck")
    tv.isGrammarCheckingEnabled = false
    setWrap(Settings.flag("wrapLines"), tv, scroll)

    if textKit2 {   // anything that touches `layoutManager` silently switches the view to TextKit 1: say so
        let watch = FallbackWatch()
        NotificationCenter.default.addObserver(watch, selector: #selector(FallbackWatch.fell), name: NSTextView.willSwitchToNSLayoutManagerNotification, object: tv)
        objc_setAssociatedObject(tv, &FallbackWatch.key, watch, .OBJC_ASSOCIATION_RETAIN)          // gone with the text view, and its observing with it
    }
    let highlighter = highlight ? Highlighter(tv) : nil
    return EditorParts(scroll: scroll, textView: tv, highlighter: highlighter)
}

/// The space round the text: beside it what `textInset` says, above and below it 8 points.
func textInset() -> NSSize { NSSize(width: max(0, Settings.number("textInset")), height: 8) }

/// The theme's text, background, caret and selection colours (the system's when `themeCanvas` is 0 or no theme is found).
func applyCanvas(_ tv: NSTextView, _ scroll: NSScrollView) {
    tv.textColor = Palette.text
    tv.backgroundColor = Palette.background
    tv.drawsBackground = true
    tv.insertionPointColor = Palette.insertionPoint
    tv.selectedTextAttributes = [.backgroundColor: Palette.selection ?? .selectedTextBackgroundColor]
    scroll.backgroundColor = Palette.background
    scroll.drawsBackground = true
}

func setWrap(_ wrap: Bool, _ tv: NSTextView, _ scroll: NSScrollView) {
    guard let container = tv.textContainer else { return }
    if container.widthTracksTextView == wrap, tv.autoresizingMask.contains(.width) == wrap { return }       // it is so already, and its size is right
    scroll.hasHorizontalScroller = !wrap
    tv.isHorizontallyResizable = !wrap
    container.widthTracksTextView = wrap
    if wrap {
        let clip = scroll.contentView, width = clip.bounds.width - clip.contentInsets.left - clip.contentInsets.right       // without the line numbers, which stand over the clip view
        if width > 0 { tv.setFrameSize(NSSize(width: width, height: tv.frame.height)) }      // it grew as wide as the longest line
        container.size = NSSize(width: max(0, width - 2 * tv.textContainerInset.width), height: CGFloat.greatestFiniteMagnitude)
        tv.autoresizingMask = [.width]
    } else {
        container.size = NSSize(width: CGFloat.greatestFiniteMagnitude, height: CGFloat.greatestFiniteMagnitude)
        tv.autoresizingMask = []
    }
    (tv as? EditorTextView)?.look?.widthChanged()
}

// MARK: document and window

@objc(EditorDocument)
final class EditorDocument: NSDocument {
    var text = ""
    var encoding: String.Encoding = .utf8
    /// The file is not valid UTF-8: it is shown read-only, in the encoding that was chosen in the status bar (else UTF-16 when it starts as such a file does, else Latin-1, the one
    /// reading that never fails), and is not saved until it is made UTF-8 there.
    private(set) var notUTF8 = false
    var chosenEncoding: String.Encoding?
    /// Its bytes as they were read: Undo brings them back, not a text that was encoded again.
    private(set) var foreignBytes: Data?
    private var toldNotUTF8 = false
    /// For the self-test: the error of the last failed reload, which is otherwise shown in an alert.
    static var quietErrors = false
    var lastReloadError: Error?
    var lineEnding: (name: String, unit: unichar) = ("LF", 10)
    var lineBreak: String { LineEnd.text(lineEnding.name) }
    var controller: EditorWindowController?

    override class var autosavesInPlace: Bool { true }

    // MARK: a file that another program changes

    /// For the self-test: answers without a sheet: "keep" or "load" for a file that is no text any more, "keep" or "cancel" for closing over places that wait for an answer,
    /// "write", "drop" or "cancel" for closing when the file is gone.
    static var answer: String? { get { answers?() } set { answers = newValue.map { word in { word } } } }
    static var answers: (() -> String)?     // one for each question
    private var watcher: DiskWatcher?
    private var asking = false
    private struct DiskVersion: Equatable {
        var url: URL
        let size: Int
        let digest: SHA256.Digest

        init(_ data: Data, at url: URL) {
            self.url = url.standardizedFileURL
            size = data.count
            digest = SHA256.hash(data: data)
        }
    }

    /// The file as it was last read or written here, or as its text was last merged into the window; `diskText` is that text, what the window's changes are measured against.
    private var diskBaseline: DiskVersion?
    private var diskText = ""
    private var dataBeingSaved: Data?
    private static let utf8BOM = Data([0xef, 0xbb, 0xbf])
    private(set) var hasUTF8BOM = false
    /// How the text is written, in the window and in the file.
    struct Form: Equatable { var encoding: String.Encoding, bom: Bool, foreign: Bool }
    var form: Form {
        get { Form(encoding: encoding, bom: hasUTF8BOM, foreign: notUTF8) }
        set { (encoding, hasUTF8BOM, notUTF8) = (newValue.encoding, newValue.bom, newValue.foreign) }
    }
    private var diskForm: Form?

    override var fileURL: URL? {
        didSet {
            guard fileURL != oldValue else { return }
            // A move keeps the last read or written bytes. A Save As has already recorded its new URL.
            if let url = fileURL?.standardizedFileURL, let oldURL = oldValue?.standardizedFileURL {
                if diskBaseline?.url == oldURL { diskBaseline?.url = url }
            }
            controller?.nameChanged()
            controller?.parts.highlighter?.use(fileName: fileURL?.lastPathComponent)      // a new name (Save As) can mean another syntax
            watcher?.stop(); watcher = nil
            if let url = fileURL, Settings.flag("reloadOnDiskChange") { watcher = DiskWatcher(url: url) { [weak self] in self?.diskChanged() } }
        }
    }

    /// NSFilePresenter: another program changed the file. NSDocument's own answer is not called (CotEditor does the same, and so do the PDF
    /// and HTML viewers here): it reverts an unedited document by itself, which raced the DiskWatcher's reload when `reloadOnDiskChange`
    /// is on and went against the setting when it is off ("the window keeps what it has until you revert").
    override func presentedItemDidChange() {}

    /// For different bytes on disk, the file's changes are merged into the window (`Merge`): its own changes stay, the program's are taken and marked (`OutsideChanges`), and nothing is
    /// asked. With `asked` (View > Reload, and before every save) it does so whatever the setting says.
    func diskChanged(asked: Bool = false) {
        guard asked || Settings.flag("reloadOnDiskChange"), let url = fileURL, !asking else { return }
        if isLost { controller?.sayLost(); return }
        if controller?.endLost() == true, isDocumentEdited { compareWithFile() }        // it is back: what waited for that is saved
        guard let disk = try? Data(contentsOf: url) else { return }
        let version = DiskVersion(disk, at: url)
        let modified = (try? url.resourceValues(forKeys: [.contentModificationDateKey]))?.contentModificationDate
        if version == diskBaseline {
            fileModificationDate = modified ?? fileModificationDate
            return
        }
        if !asked, controller?.parts.textView.hasMarkedText() == true {     // a character is being composed: the text must not change under it
            DispatchQueue.main.asyncAfter(deadline: .now() + Settings.number("diskChangeDelayMs") / 1000) { [weak self] in self?.diskChanged() }
            return
        }
        guard let controller, !notUTF8, let new = String(data: disk, encoding: .utf8) else { noText(url, version, modified); return }
        let mine = controller.currentString(), r = Merge.merge(base: diskText, mine: mine, disk: new, marks: controller.outside.marks)
        diskBaseline = version
        diskText = new
        let chosen = form == diskForm ? nil : form          // a choice in the status bar that is not saved yet stays
        form = Form(encoding: .utf8, bom: disk.starts(with: Self.utf8BOM), foreign: false)
        diskForm = form
        if let chosen { form = chosen }
        controller.showForm(self)
        lineEnding = detectLineEnding(Data(r.text.utf8))
        fileModificationDate = modified ?? fileModificationDate
        controller.take(r, instead: mine, document: self)
        text = r.text
        compareWithFile()
    }

    /// The window is edited, or not, by a change of the file or by a choice too. AppKit hears of neither, and would close such a window, or not save it by itself, as if nothing were to be saved.
    func compareWithFile() { updateChangeCount(.changeDone) }

    /// Whether the window is edited is whether its text, or how it is written, is another one than the file's. AppKit counts edits instead, and tells of one only after the event: with a text that was taken
    /// from the file it would say edited, and unedited after an undo that goes back before it.
    override func updateChangeCount(_ change: NSDocument.ChangeType) {
        guard change == .changeDone || change == .changeUndone || change == .changeRedone, fileURL != nil, let storage = controller?.parts.textView.textStorage else { super.updateChangeCount(change); return }
        let file = diskText as NSString
        if form == diskForm, storage.length == file.length, storage.mutableString.isEqual(to: diskText) { super.updateChangeCount(.changeCleared); return }
        super.updateChangeCount(change)
        if !isDocumentEdited { super.updateChangeCount(.changeDone) }
    }

    /// The file is not UTF-8 now (or was not, and the window is read-only): there is nothing to merge. An unedited window shows it, an edited one asks.
    private func noText(_ url: URL, _ version: DiskVersion, _ modified: Date?) {
        if !isDocumentEdited { loadFromDisk(url); return }
        let choose = { [weak self] (loadIt: Bool) in
            guard let self else { return }
            self.asking = false
            guard self.fileURL == url else { return }
            if loadIt { self.loadFromDisk(url) }
            else {
                self.diskBaseline = version
                self.fileModificationDate = modified ?? self.fileModificationDate   // kept: no second question at the save
            }
        }
        asking = true
        if let answer = EditorDocument.answer { choose(answer == "load"); return }
        let alert = NSAlert()
        alert.messageText = "“\(url.lastPathComponent)” was changed by another program and is not UTF-8 text any more."
        alert.informativeText = "This window has changes that are not saved. Keep yours (the file on disk is replaced when you save), or load the file on disk (your changes are lost)."
        alert.addButton(withTitle: "Keep Mine"); alert.addButton(withTitle: "Load the File on Disk")
        if let window = controller?.window { alert.beginSheetModal(for: window) { choose($0 == .alertSecondButtonReturn) } }
        else { choose(alert.runModal() == .alertSecondButtonReturn) }
    }

    // MARK: saving never writes over what another program wrote meanwhile

    private static let changedMeanwhile = NSError(domain: "ColophonFile", code: 1, userInfo: [NSLocalizedDescriptionKey: "Another program changed the file while it was being saved."])

    /// The places that had two versions before the save that is on its way looked at the file. Where it finds a new one it stops: nobody has seen the other program's lines yet.
    private var waitingBefore: [OutsideChanges.Waiting]?
    private var waiting: [OutsideChanges.Waiting] { controller?.outside.waiting ?? [] }

    /// The file is not where it was: moved, renamed or deleted by a program that AppKit does not hear of. It is not written again by itself, whoever took it away may have meant it.
    var isLost: Bool {
        guard let url = fileURL, diskBaseline?.url == url.standardizedFileURL else { return false }
        return !FileManager.default.fileExists(atPath: url.path)
    }
    private func writeAgain(_ done: @escaping (Error?) -> Void) {
        guard let url = fileURL else { done(Self.stopped); return }
        save(to: url, ofType: fileType ?? "Markdown and text", for: .saveOperation, completionHandler: done)
    }
    /// The answer that AppKit's selectors want: (document, yes, context).
    private func tell(_ delegate: Any?, _ selector: Selector?, _ yes: Bool, _ context: UnsafeMutableRawPointer?) {
        guard let selector, let to = delegate as AnyObject?, let method = to.method(for: selector) else { return }
        typealias Answer = @convention(c) (AnyObject, Selector, NSDocument, Bool, UnsafeMutableRawPointer?) -> Void
        unsafeBitCast(method, to: Answer.self)(to, selector, self, yes, context)
    }
    /// The user was asked about it and closes the window: nothing asks again.
    private var dropped = false
    private static let stopped = NSError(domain: NSCocoaErrorDomain, code: NSUserCancelledError)

    /// Before AppKit compares the dates of the file: it would ask whether to save anyway.
    override func save(withDelegate delegate: Any?, didSave: Selector?, contextInfo: UnsafeMutableRawPointer?) {
        waitingBefore = waiting
        diskChanged(asked: true)
        if isLost {         // AppKit writes no file that is gone
            writeAgain { [self] error in
                if let error, (error as NSError).code != NSUserCancelledError, !EditorDocument.quietErrors { presentError(error) }
                tell(delegate, didSave, error == nil, contextInfo)
            }
            return
        }
        super.save(withDelegate: delegate, didSave: didSave, contextInfo: contextInfo)
    }

    /// The document is not saved by itself while a place waits for an answer: the other program's lines are only in this window then. A save that is asked for is made.
    override func autosave(withImplicitCancellability cancellable: Bool, completionHandler: @escaping (Error?) -> Void) {
        waitingBefore = waiting
        diskChanged(asked: true)
        if cancellable, !waiting.isEmpty || isLost { waitingBefore = nil; completionHandler(Self.stopped); return }
        if isLost, isDocumentEdited {       // the app quits: AppKit saves every document then, and asks nothing
            let write = { super.autosave(withImplicitCancellability: cancellable, completionHandler: completionHandler) }
            askAboutLost("Quit") { [self] in
                switch $0 {
                case .write: write()
                case .drop: drop(); completionHandler(nil)
                case .cancel: completionHandler(Self.stopped)
                }
            }
            return
        }
        super.autosave(withImplicitCancellability: cancellable, completionHandler: completionHandler)
    }

    /// Loads the file on disk into the window (the caret stays where it was). A reload that fails says why and leaves the window as it was.
    func loadFromDisk(_ url: URL) {
        let caret = controller?.parts.textView.selectedRange().location ?? 0
        do {
            try revert(toContentsOf: url, ofType: fileType ?? "Markdown and text")
            updateChangeCount(.changeCleared)
            lastReloadError = nil
        } catch {
            lastReloadError = error
            if !EditorDocument.quietErrors {
                if let window = controller?.window { presentError(error, modalFor: window, delegate: nil, didPresent: nil, contextInfo: nil) }
                else { presentError(error) }
            }
            return
        }
        if let tv = controller?.parts.textView { tv.setSelectedRange(NSRange(location: min(caret, (tv.string as NSString).length), length: 0)) }
        tellNotUTF8()
    }

    // the system's names for the types beside the app's own: with its own names alone AppKit finds nothing the app could open and turns File > Open… off
    override class var readableTypes: [String] { ["Markdown and text"] + super.readableTypes }
    override class var writableTypes: [String] { ["Markdown and text"] }
    override class func canConcurrentlyReadDocuments(ofType typeName: String) -> Bool { false }

    override func makeWindowControllers() {
        let c = EditorWindowController(document: self)
        addWindowController(c)
        controller = c
    }

    /// Closing an empty new document never asks whether to keep it, whatever the change count says.
    override func canClose(withDelegate delegate: Any, shouldClose shouldCloseSelector: Selector?, contextInfo: UnsafeMutableRawPointer?) {
        if fileURL == nil, isDocumentEdited, (controller?.currentString() ?? text).isEmpty { updateChangeCount(.changeCleared) }
        let go = { super.canClose(withDelegate: delegate, shouldClose: shouldCloseSelector, contextInfo: contextInfo) }
        let stay = { [self] in tell(delegate, shouldCloseSelector, false, contextInfo) }
        let file = { [self] in
            guard isLost, !dropped else { go(); return }
            askAboutLost("Close") { [self] in
                switch $0 {
                case .write: writeAgain { $0 == nil ? go() : stay() }
                case .drop: drop(); go()
                case .cancel: stay()
                }
            }
        }
        guard let outside = controller?.outside, outside.both > 0 else { file(); return }
        askAboutBoth("Keep Mine and Close") { keep in
            if keep { outside.keepMine(); file() } else { stay() }
        }
    }

    private func drop() { dropped = true; super.updateChangeCount(.changeCleared) }

    private enum Lost { case write, drop, cancel }
    /// Closing or quitting while the file is gone: the text is nowhere but in this window.
    private func askAboutLost(_ leave: String, _ done: @escaping (Lost) -> Void) {
        if let answer = EditorDocument.answer { done(answer == "write" ? .write : answer == "drop" ? .drop : .cancel); return }
        let a = NSAlert()
        a.messageText = "“\(displayName ?? "")” is not on the disk any more."
        a.informativeText = "It was moved, renamed or deleted. Its text is only in this window."
        a.addButton(withTitle: "Write It Again and \(leave)"); a.addButton(withTitle: "Cancel"); a.addButton(withTitle: "\(leave) Without It")
        let answer: (NSApplication.ModalResponse) -> Void = { done($0 == .alertFirstButtonReturn ? .write : $0 == .alertThirdButtonReturn ? .drop : .cancel) }
        if let window = controller?.window, window.isVisible { a.beginSheetModal(for: window, completionHandler: answer) } else { answer(a.runModal()) }
    }

    /// Closing would drop the other program's lines at the places that wait for an answer: they are nowhere but in this window.
    private func askAboutBoth(_ go: String, _ done: @escaping (Bool) -> Void) {
        if let answer = EditorDocument.answer { done(answer == "keep"); return }
        let n = controller?.outside.both ?? 0, a = NSAlert()
        a.messageText = n == 1 ? "You and another program changed the same lines of “\(displayName ?? "")”." : "You and another program changed the same lines of “\(displayName ?? "")” in \(n) places."
        a.informativeText = "Your lines are in the text. The other program's are only in the cards under them, and are gone when the window closes."
        a.addButton(withTitle: go); a.addButton(withTitle: "Cancel")
        if let window = controller?.window, window.isVisible { a.beginSheetModal(for: window) { done($0 == .alertFirstButtonReturn) } } else { done(a.runModal() == .alertFirstButtonReturn) }
    }

    /// Whether quitting has something to ask about this document that AppKit does not know of.
    var asksBeforeQuit: Bool { !waiting.isEmpty || isLost && !dropped }

    /// Quitting: `done(nil)` when a document may not go (it comes to the front), or with what is to be done once nothing else holds the app back: until then every window stays as it is,
    /// with the other program's lines. `agreed`: the places whose question was answered.
    static func reviewBeforeQuit(_ agreed: [ObjectIdentifier: [OutsideChanges.Waiting]] = [:], _ done: @escaping ((() -> Void)?) -> Void) {
        let all = NSDocumentController.shared.documents.compactMap { $0 as? EditorDocument }
        if let next = all.first(where: { $0.controller?.outside.unseen(agreed[ObjectIdentifier($0)] ?? []) == true }) {
            next.controller?.window?.makeKeyAndOrderFront(nil)
            next.askAboutBoth("Keep Mine and Quit") { keep in
                guard keep else { done(nil); return }
                var more = agreed
                more[ObjectIdentifier(next)] = next.waiting
                reviewBeforeQuit(more, done)
            }
        } else if let next = all.first(where: { $0.isLost && !$0.dropped }) {
            next.controller?.window?.makeKeyAndOrderFront(nil)
            next.askAboutLost("Quit") {
                switch $0 {
                case .write: next.writeAgain { if $0 == nil { reviewBeforeQuit(agreed, done) } else { done(nil) } }
                case .drop: next.dropped = true; reviewBeforeQuit(agreed, done)
                case .cancel: all.forEach { $0.dropped = false }; done(nil)
                }
            }
        } else {
            done { all.forEach { $0.controller?.outside.keepMine() } }
        }
    }

    override func read(from url: URL, ofType typeName: String) throws {
        let data = try Data(contentsOf: url)
        try read(from: data, ofType: typeName)
        diskBaseline = DiskVersion(data, at: url)
    }

    override func read(from data: Data, ofType typeName: String) throws {
        if let s = String(data: data, encoding: .utf8) {
            text = s
            form = Form(encoding: .utf8, bom: data.starts(with: Self.utf8BOM), foreign: false)
            foreignBytes = nil
            lineEnding = detectLineEnding(data)
        } else {
            let wide = data.starts(with: [0xff, 0xfe]) || data.starts(with: [0xfe, 0xff]), tries = [chosenEncoding, wide ? .utf16 : nil, .isoLatin1].compactMap { $0 }
            guard let (s, e) = tries.lazy.compactMap({ e in String(data: data, encoding: e).map { ($0, e) } }).first else { throw NSError(domain: NSCocoaErrorDomain, code: NSFileReadInapplicableStringEncodingError) }
            text = s
            form = Form(encoding: e, bom: false, foreign: true)
            foreignBytes = data
            lineEnding = detectLineEnding(Data(s.utf8))
        }
        diskForm = form
        diskText = text
        controller?.load(text, document: self)   // a revert: the window exists already
    }

    override func showWindows() {
        super.showWindows()
        tellNotUTF8()
    }

    /// Says once, in a sheet on the window, that the file is shown read-only because it is not UTF-8.
    private func tellNotUTF8() {
        guard notUTF8, !toldNotUTF8, let window = controller?.window, window.isVisible else { return }
        toldNotUTF8 = true
        let a = NSAlert()
        a.messageText = "“\(displayName ?? "This file")” is not UTF-8 text."
        a.informativeText = "It is shown read-only, read as \(encodingDisplayName(encoding)). pdfmd builds UTF-8 text only. A click on the encoding in the status bar reads it as another one, or converts it to UTF-8."
        a.beginSheetModal(for: window, completionHandler: nil)
    }

    /// A file that is not UTF-8 is not written, it cannot be edited (no menu item reaches this for it; this is the last word). Only Undo of its conversion is: its own bytes again.
    private var nothingToSave: Bool { notUTF8 && !isDocumentEdited }
    static let notUTF8Error = NSError(domain: NSCocoaErrorDomain, code: NSFileWriteInapplicableStringEncodingError, userInfo: [
        NSLocalizedDescriptionKey: "This file is not UTF-8 text, so it is open read-only and is not saved.",
        NSLocalizedRecoverySuggestionErrorKey: "Convert it to UTF-8 with a click on the encoding in the status bar."])

    override func validateUserInterfaceItem(_ item: NSValidatedUserInterfaceItem) -> Bool {
        let saving = [#selector(NSDocument.save(_:)), #selector(NSDocument.saveAs(_:)), #selector(NSDocument.saveTo(_:))]
        if nothingToSave, let action = item.action, saving.contains(action) { return false }
        return super.validateUserInterfaceItem(item)
    }

    override func save(to url: URL, ofType typeName: String, for saveOperation: NSDocument.SaveOperationType, completionHandler: @escaping (Error?) -> Void) {
        if nothingToSave { completionHandler(EditorDocument.notUTF8Error); return }
        let known = waitingBefore ?? waiting
        waitingBefore = nil
        if url.standardizedFileURL == diskBaseline?.url {
            diskChanged(asked: true)
            if controller?.outside.unseen(known) == true { completionHandler(Self.stopped); return }
        }
        super.save(to: url, ofType: typeName, for: saveOperation) { [weak self] error in
            if let self, let e = error as NSError?, e.domain == Self.changedMeanwhile.domain {
                // merged and written again; not while the question about a file that is no text any more is open: its answer comes first
                if self.asking { completionHandler(Self.stopped) }
                else { self.save(to: url, ofType: typeName, for: saveOperation, completionHandler: completionHandler) }
                return
            }
            if error == nil, self?.isLost == false { _ = self?.controller?.endLost(); self?.dropped = false }
            completionHandler(error)
            self?.controller?.statusBar.refresh()   // the size on disk changed
            self?.controller?.sidebar.server?.refresh()
        }
    }

    override func data(ofType typeName: String) throws -> Data {
        if let dataBeingSaved { return dataBeingSaved }
        if notUTF8, let foreignBytes { return foreignBytes }
        let s = controller?.currentString() ?? text
        guard let d = s.data(using: encoding) else { throw NSError(domain: NSCocoaErrorDomain, code: NSFileWriteInapplicableStringEncodingError) }
        return hasUTF8BOM ? Self.utf8BOM + d : d
    }

    override func writeSafely(to url: URL, ofType typeName: String, for saveOperation: NSDocument.SaveOperationType) throws {
        switch saveOperation {
        case .saveOperation, .saveAsOperation, .autosaveInPlaceOperation, .autosaveAsOperation:
            break
        default:
            try super.writeSafely(to: url, ofType: typeName, for: saveOperation)
            return
        }
        // NSDocument can write to a temporary URL first. Give it this snapshot and record it only once the safe write succeeds.
        if diskBaseline?.url == url.standardizedFileURL, let now = try? Data(contentsOf: url), DiskVersion(now, at: url) != diskBaseline { throw Self.changedMeanwhile }
        let data = try data(ofType: typeName), saved = controller?.currentString() ?? text, written = form
        dataBeingSaved = data
        defer { dataBeingSaved = nil }
        try super.writeSafely(to: url, ofType: typeName, for: saveOperation)
        diskBaseline = DiskVersion(data, at: url)
        diskText = saved
        diskForm = written
    }

    override func fileNameExtension(forType typeName: String, saveOperation: NSDocument.SaveOperationType) -> String? {
        fileURL?.pathExtension.isEmpty == false ? fileURL!.pathExtension : Self.stubExtension()
    }

    // MARK: the name of a new document

    /// The name a new, unsaved document has (its window's title and the save panel's proposal): the setting `newFileName`.
    static func stubName() -> String {
        let name = Settings.string("newFileName").trimmingCharacters(in: .whitespacesAndNewlines)
        return name.isEmpty ? "Untitled" : name
    }

    /// The extension it gets when it is saved (`newFileExtension`, with or without the dot; the word none = no extension, the name is saved as typed;
    /// an empty setting is the default, md, like every text setting).
    static func stubExtension() -> String {
        let ext = Settings.string("newFileExtension").trimmingCharacters(in: CharacterSet(charactersIn: ". \t\n"))
        return ext.lowercased() == "none" ? "" : ext
    }

    /// "Untitled" and "Untitled 2" of the system, with the stub name in place of the first word.
    override var displayName: String! {
        get {
            let name: String = super.displayName
            guard fileURL == nil, name.hasPrefix("Untitled") else { return name }
            return Self.stubName() + name.dropFirst("Untitled".count)
        }
        set { super.displayName = newValue }
    }

    /// The save panel of a new document proposes `Untitled.md` with the extension showing, which the panel selects without (typing replaces
    /// `Untitled` and keeps `.md`); a name typed without an extension gets it, one typed with another (`.txt`) keeps its own.
    override func prepareSavePanel(_ panel: NSSavePanel) -> Bool {
        guard super.prepareSavePanel(panel) else { return false }
        guard fileURL == nil else { return true }
        let ext = Self.stubExtension()
        panel.allowsOtherFileTypes = true
        panel.isExtensionHidden = false
        panel.canSelectHiddenExtension = false
        if let type = ext.isEmpty ? nil : UTType(filenameExtension: ext) { panel.allowedContentTypes = [type] } else { panel.allowedContentTypes = [] }
        let base: String = displayName
        panel.nameFieldStringValue = ext.isEmpty ? base : base + "." + ext
        return true
    }
}

/// The window's content from the top: the find bar, the editor, the strip that says a problem, the status bar (all but the editor with a height of 0 when hidden).
final class EditorContent: NSView {
    var editor: NSView!
    var strip: NoticeStrip!
    var bar: StatusBar!
    var find: FindBar!

    func place() {
        let h = bar.isHidden ? 0 : StatusBar.height
        let s = strip.height(for: bounds.width)
        bar.frame = NSRect(x: 0, y: 0, width: bounds.width, height: h)
        strip.frame = NSRect(x: 0, y: h, width: bounds.width, height: s)
        let f = min(find.height(in: bounds.size), max(0, bounds.height - h - s))
        find.frame = NSRect(x: 0, y: bounds.height - f, width: bounds.width, height: f)
        editor.frame = NSRect(x: 0, y: h + s, width: bounds.width, height: max(0, bounds.height - h - s - f))
    }

    override func layout() {
        super.layout()
        place()
    }

    override func resizeSubviews(withOldSize oldSize: NSSize) {
        super.resizeSubviews(withOldSize: oldSize)
        place()
    }
}

final class EditorWindowController: NSWindowController, NSMenuItemValidation {
    private(set) var parts: EditorParts!
    private(set) var statusBar: StatusBar!
    let strip = NoticeStrip(frame: .zero)
    private(set) var stats: TextStats!
    private(set) var content: EditorContent!
    private(set) var ruler: LineNumberRuler!
    /// The matching bracket, or the other places of the selected word.
    private(set) var pairs: PairMarks!
    private(set) var find: FindBar!
    private(set) var split: EditorSplit!
    /// The places that another program changed in the file.
    private(set) var outside: OutsideChanges!
    let sidebar = SidebarController()
    let bar = EditorBar()
    let builder = BuildController()
    let exporter = ExportController()
    let studio = StudioController()
    private(set) lazy var attacher = Attacher(self)
    private var look: WindowLook?

    init(document: EditorDocument) {
        let window = NSWindow(contentRect: NSRect(x: 0, y: 0, width: 900, height: 700),
                              styleMask: [.titled, .closable, .miniaturizable, .resizable],
                              backing: .buffered, defer: false)
        window.isReleasedWhenClosed = false
        bar.install(in: window)
        window.takePlace(named: "pdfmdedit.window")
        window.tabbingIdentifier = AppDelegate.tabGroup   // File > New Tab (command T) and Window > Merge All Windows put these together
        super.init(window: window)
        shouldCascadeWindows = false            // `stepAside` does it
        content = EditorContent(frame: window.contentLayoutRect)
        parts = makeEditor(frame: content.bounds, highlight: true)
        parts.textView.lineBreak = { [weak document] in document?.lineBreak ?? "\n" }
        outside = OutsideChanges(parts.textView) { [weak self] in self?.parts.highlighter?.visibleCharacters() }
        statusBar = StatusBar(frame: .zero)
        stats = TextStats(parts.textView)
        statusBar.attach(stats)
        ruler = LineNumberRuler(scroll: parts.scroll, textView: parts.textView, stats: stats)
        parts.scroll.verticalRulerView = ruler
        pairs = PairMarks(parts.textView)
        find = FindBar(parts.textView)
        content.find = find
        find.changed = { [weak self] in self?.content.place() }
        parts.scroll.hasVerticalRuler = true
        statusBar.fileURL = document.fileURL
        parts.highlighter?.use(fileName: document.fileURL?.lastPathComponent)
        content.editor = parts.scroll
        content.bar = statusBar
        content.strip = strip
        outside.changed = { [weak self] in self?.outsideChanged() }
        for name in [Notification.Name.NSUndoManagerDidUndoChange, .NSUndoManagerDidRedoChange] { NotificationCenter.default.addObserver(self, selector: #selector(undone), name: name, object: document.undoManager) }
        outside.kept = { [weak self] in (self?.document as? EditorDocument)?.compareWithFile() }
        strip.changed = { [weak self] in self?.content.place() }
        content.addSubview(parts.scroll)
        content.addSubview(strip)
        content.addSubview(statusBar)
        content.addSubview(find)
        split = EditorSplit(sidebar: sidebar, text: content, size: window.contentLayoutRect.size)
        window.contentViewController = split
        window.initialFirstResponder = parts.textView
        showStatusBar()
        showLineNumbers()
        load(document.text, document: document)
        look = WindowLook(window) { [weak self] in self?.settingsChanged() }
        builder.owner = self
        exporter.owner = self
        studio.owner = self
        bar.owner = self
        sidebar.owner = self
        split.sidebarChanged = { [weak self] shown in
            guard let self else { return }
            shown ? self.sidebar.start() : self.sidebar.stop()
            Settings.store.set(shown ? 1 : 0, forKey: "sidebarShown")       // the next window opens as this one is
            self.bar.refresh()
        }
        say("")
        NotificationCenter.default.addObserver(self, selector: #selector(closeStudio(_:)), name: NSWindow.willCloseNotification, object: window)
        NotificationCenter.default.addObserver(self, selector: #selector(tabShown(_:)), name: NSWindow.didBecomeMainNotification, object: window)
        NotificationCenter.default.addObserver(self, selector: #selector(textEdited), name: NSText.didChangeNotification, object: parts.textView)
        if Settings.int("startupWindow") == 1 { studio.show(growWindow: false) }
        if Settings.flag("sidebarShown") { split.setSidebar(true, animated: false) }
        bar.refresh()
    }

    @objc private func textEdited() {
        builder.textEdited()
        exporter.textEdited()
        endOffer()
    }

    /// The line under the file's name: what a build or an export says, else the folder the file is in ("notes", or "notes/parts" for a part).
    func say(_ state: String) {
        window?.subtitle = state.isEmpty ? Self.place(of: (document as? EditorDocument)?.fileURL) : state
        atRest = state.isEmpty
    }
    private var atRest = true

    static func place(of file: URL?) -> String {
        guard let folder = file?.deletingLastPathComponent() else { return "" }
        let project = StudioServer.projectFolder(of: file!)
        return project.lastPathComponent + (project == folder ? "" : "/" + folder.lastPathComponent)
    }

    override var document: AnyObject? { didSet { nameChanged() } }

    /// The document has another name or folder (Save As, or moved in the Finder).
    func nameChanged() {
        if atRest { say("") }
        sidebar.documentChanged()
        studio.documentChanged()
        bar.refresh()
    }

    deinit { NotificationCenter.default.removeObserver(self) }

    @objc private func closeStudio(_ notification: Notification) { TabPanes.closing(self); studio.close(); sidebar.stop() }
    @objc private func tabShown(_ notification: Notification) { TabPanes.shown(self) }

    /// A setting was changed in the Preferences window: apply what can be applied to this open window (the text engine cannot).
    @objc func settingsChanged() { keepingPlace(applySettings) }
    private func applySettings() {
        let tv = parts.textView
        let font = editorFont(larger: larger)
        if tv.font != font { tv.font = font }
        tv.look?.apply()
        applyCanvas(tv, parts.scroll)
        setWrap(Settings.flag("wrapLines"), tv, parts.scroll)
        if tv.textContainerInset != textInset() {
            tv.textContainerInset = textInset()
            tv.look?.widthChanged()
        }
        tv.isContinuousSpellCheckingEnabled = Settings.flag("spellCheck")
        statusBar.applyColours()
        strip.applyColours()
        find.needsDisplay = true
        split.applySettings()
        studio.coloursChanged()
        outside.lookChanged()
        pairs.later()
        bar.refresh()
        showStatusBar()
        showLineNumbers()
        parts.highlighter?.highlightNow()
        tv.needsDisplay = true
    }

    /// Zoom In, Zoom Out and Actual Size: how many points larger than the setting `fontSize` this window shows its text. It ends with the window.
    private(set) var larger: CGFloat = 0
    @objc func zoomIn(_ sender: Any?) { show(larger: larger + CGFloat(Settings.number("fontSizeStep"))) }
    @objc func zoomOut(_ sender: Any?) { show(larger: larger - CGFloat(Settings.number("fontSizeStep"))) }
    @objc func actualSize(_ sender: Any?) { show(larger: 0) }
    private func show(larger points: CGFloat) {
        larger = max(points, 1 - CGFloat(Settings.number("fontSize")))
        settingsChanged()
    }

    /// The caret's row stays where it is in the window when it is seen, else the first row does: another font moves every row, and TextKit only guesses
    /// the heights of the rows that it has not drawn.
    private func keepingPlace(_ change: () -> Void) {
        let tv = parts.textView, clip = parts.scroll.contentView, seen = tv.visibleRect, caret = tv.selectedRange().location
        guard let window = tv.window, (tv.textStorage?.length ?? 0) > 0 else { change(); return }
        func row(_ at: Int) -> NSRect { tv.convert(window.convertFromScreen(tv.firstRect(forCharacterRange: NSRange(location: at, length: 0), actualRange: nil)), from: nil) }
        func isSeen(_ row: NSRect) -> Bool { row.height > 0 && (seen.minY..<seen.maxY).contains(row.minY) }        // one out of sight may be made up, without a height
        let side = clip.bounds.minX + clip.contentInsets.left, inset = tv.textContainerOrigin
        var at = caret, was = row(caret)
        for _ in 0..<2 where !isSeen(was) {     // only when it is needed, and twice: the older engine lays out rows for the answer, and those below them move
            let top = NSPoint(x: max(0, side) + inset.x, y: max(seen.minY, inset.y) + 1)
            if tv.textLayoutManager == nil, let layout = tv.layoutManager, let container = tv.textContainer {       // it names a row further up when it is asked for the insertion
                at = layout.characterIndexForGlyph(at: layout.glyphRange(forBoundingRect: NSRect(x: top.x - inset.x, y: top.y - inset.y, width: seen.width, height: 1), in: container).location)
            } else { at = tv.characterIndexForInsertion(at: top) }
            was = row(at)
        }
        let height = isSeen(was) ? was.minY - seen.minY : 0
        change()
        func put() {
            clip.scroll(to: clip.constrainBoundsRect(NSRect(origin: NSPoint(x: side - clip.contentInsets.left, y: row(at).minY - height), size: clip.bounds.size)).origin)
            if let layout = tv.textLayoutManager { layout.textViewportLayoutController.layoutViewport() }
            else if let layout = tv.layoutManager, let container = tv.textContainer { layout.ensureLayout(forBoundingRect: tv.visibleRect, in: container) }
        }
        tv.scrollRangeToVisible(NSRange(location: at, length: 0))
        put()
        put()                                   // the rows that came into sight have their real heights now
        parts.scroll.reflectScrolledClipView(clip)
    }

    /// Scrolls so that a place is at the top: a line, counted by line feeds, with a fraction (12.5 is the middle of line 12), or nil for the end. The caret stays.
    func scroll(toPlace place: Double?) {
        let tv = parts.textView, clip = parts.scroll.contentView
        guard let window = tv.window, let text = tv.textStorage?.mutableString else { return }
        func put(_ y: CGFloat) {
            clip.scroll(to: clip.constrainBoundsRect(NSRect(origin: NSPoint(x: clip.bounds.minX, y: y), size: clip.bounds.size)).origin)
            if let layout = tv.textLayoutManager { layout.textViewportLayoutController.layoutViewport() }
            else if let layout = tv.layoutManager, let container = tv.textContainer { layout.ensureLayout(forBoundingRect: tv.visibleRect, in: container) }
        }
        defer { parts.scroll.reflectScrolledClipView(clip) }
        guard let place else {
            for _ in 0..<2 { tv.scrollRangeToVisible(NSRange(location: text.length, length: 0)); put(tv.frame.maxY) }
            return
        }
        guard place > 1 else { put(-clip.contentInsets.top); return }
        var start = 0
        for _ in 1..<Int(place) {
            let r = text.range(of: "\n", options: .literal, range: NSRange(location: start, length: text.length - start))
            if r.location == NSNotFound { break }
            start = NSMaxRange(r)
        }
        let end = text.range(of: "\n", options: .literal, range: NSRange(location: start, length: text.length - start)).location
        func row(_ at: Int) -> NSRect { tv.convert(window.convertFromScreen(tv.firstRect(forCharacterRange: NSRange(location: at, length: 0), actualRange: nil)), from: nil) }
        tv.scrollRangeToVisible(NSRange(location: start, length: 0))
        for _ in 0..<2 {                         // the rows that came into sight have their real heights the second time
            let first = row(start), last = row(end == NSNotFound ? text.length : end)
            put(first.minY + max(0, last.maxY - first.minY) * CGFloat(place - place.rounded(.down)))
        }
    }

    private func showLineNumbers() {
        parts.scroll.rulersVisible = Settings.flag("lineNumbers")
        ruler.applySettings()
    }

    private func showStatusBar() {
        statusBar.isHidden = !Settings.flag("statusBar")
        statusBar.refresh()
        content.place()
    }

    required init?(coder: NSCoder) { fatalError("not used") }

    /// The encoding in the status bar; a file that is not UTF-8 is read-only (a revert, or its conversion, can change that either way).
    func showForm(_ document: EditorDocument) {
        statusBar.encodingName = document.encodingName
        parts.textView.isEditable = !document.notUTF8
        statusBar.refresh()
    }

    func load(_ text: String, document: EditorDocument) {
        statusBar.encodingMenu = { [weak document] in document?.encodingMenu() }
        showForm(document)
        statusBar.lineEndingName = document.lineEnding.name
        statusBar.fileURL = document.fileURL
        stats.lineBreak = document.lineEnding.unit
        outside.reset()
        parts.textView.string = text
        stats.reset()
        ruler.reset()
        parts.textView.setSelectedRange(NSRange(location: 0, length: 0))
        parts.textView.undoManager?.removeAllActions()
        parts.highlighter?.use(fileName: document.fileURL?.lastPathComponent)
        parts.highlighter?.highlightNow()
        sidebar.documentChanged()
        studio.textEdited()
    }

    // MARK: what another program changed

    /// The merge of the window's text (`mine`) with the file: into the text, with the marks, and a word in the strip where the window has to say more than they do.
    func take(_ r: Merge.Result, instead mine: String, document: EditorDocument) {
        let whole = Double(r.share) > Settings.number("outsideWholeFilePercent"), marked = Settings.flag("outsideMarks") && !whole, had = outside.both, offer = anew
        statusBar.lineEndingName = document.lineEnding.name
        stats.lineBreak = document.lineEnding.unit
        outside.take(Merge.Result(text: r.text, edits: r.edits, marks: marked ? r.marks : r.marks.filter { $0.kind == .both }, share: r.share))
        parts.highlighter?.highlightNow()
        if outside.both > 0, outside.both != had || r.marks.contains(where: { $0.kind == .both }) { sayBoth() }
        else if whole || offer != nil, Settings.flag("outsideMarks"), !r.edits.isEmpty { sayWhole(max(r.share, offer?.share ?? 0), offer?.was ?? mine) }      // still the text before the first of them
    }

    /// The offer to put back a file that was written anew: the text before, and the share that changed. It ends with the first edit in the window: Put Back would take that out too.
    private var anew: (was: String, share: Int)?
    private func endOffer() {
        guard anew != nil else { return }
        anew = nil
        if let said, strip.text == said { strip.hide(); self.said = nil }
    }

    /// The sentence that is in the strip about the file; a problem of a build that took its place is left alone.
    private var said: String?
    private func tell(_ text: String, _ whole: String?, _ symbol: String, _ tint: NSColor, _ actions: [NoticeStrip.Action]) {
        said = text
        strip.show(text, whole: whole, symbol: symbol, tint: tint, actions: actions)
    }

    private func sayBoth() {
        let n = outside.both
        tell(n == 1 ? "You and another program changed the same lines. Yours are in the text, the other ones stand under them."
                    : "You and another program changed the same lines in \(n) places. Yours are in the text, the other ones stand under them.",
             "The file is not saved by itself until you have chosen; Save writes your lines.", "arrow.triangle.branch", Palette.bothChanged, [.init(title: "Show") { [weak self] in self?.showOutside(.both) }])
    }

    /// The file is gone (`isLost`): the text is not written again by itself.
    func sayLost() {
        guard let document = document as? EditorDocument, !lost else { return }
        lost = true
        tell("This file is not on the disk any more: it was moved, renamed or deleted. Its text is only in this window.", nil, "questionmark.folder", Palette.bothChanged, [
            .init(title: "Write It Again") { [weak document] in document?.save(nil) }])
    }
    /// It is back, or written again. Whether it was gone.
    func endLost() -> Bool {
        guard lost else { return false }
        lost = false
        if let said, strip.text == said { strip.hide(); self.said = nil }
        return true
    }
    private var lost = false

    private func sayWhole(_ share: Int, _ mine: String) {
        anew = (mine, share)
        tell("Another program wrote most of this file anew (\(share) %).", nil, "doc.badge.arrow.up", Palette.outside, [
            .init(title: "Compare") { [weak self] in
                guard let self else { return }
                self.endOffer()
                self.outside.take(Merge.merge(base: mine, mine: mine, disk: self.currentString(), marks: []).marksOnly)
                self.strip.hide()
                self.showOutside(.taken)
            },
            .init(title: "Put Back") { [weak self] in
                guard let self else { return }
                let now = self.currentString()
                self.outside.take(Merge.Result(text: mine, edits: [Merge.Edit(range: NSRange(location: 0, length: (now as NSString).length), put: mine)], marks: [], share: 100))
                self.strip.hide()
            }])
    }

    private func outsideChanged() {
        statusBar.outsideChanges = outside.places.count
        if outside.both == 0, let said, strip.text == said, said.contains("same lines") { strip.hide(); self.said = nil }
    }

    /// The next place after the caret, in the middle of the view, with what stood there before.
    private func showOutside(_ kind: Merge.Mark.Kind? = nil) {
        guard let p = outside.next(after: parts.textView.selectedRange().location, only: kind) else { return }
        outside.open(p.id)
        go(to: p.range)
    }
    @objc func nextOutsideChange(_ sender: Any?) { showOutside() }
    @objc func keepOutsideChanges(_ sender: Any?) { outside.keepAll() }
    @objc func putBackOutsideChanges(_ sender: Any?) { outside.putAllBack() }

    func currentString() -> String { parts.textView.textStorage?.string ?? "" }

    /// The caret goes to the start of a line (1 = the first, one past the end = the last), in the middle of the view, and the line flashes
    /// once. Lines are counted as the status bar and the line numbers count them.
    func goTo(line: Int, column: Int = 1) {
        let tv = parts.textView
        guard let text = tv.textStorage?.mutableString else { return }
        let end = String(utf16CodeUnits: [stats.lineBreak], count: 1)
        func next(from location: Int) -> Int? {
            let r = text.range(of: end, options: .literal, range: NSRange(location: location, length: text.length - location))
            return r.location == NSNotFound ? nil : NSMaxRange(r)
        }
        var start = 0
        for _ in 1..<max(1, line) { if let n = next(from: start) { start = n } else { break } }
        var whole = NSRange(location: start, length: (next(from: start).map { $0 - 1 } ?? text.length) - start)
        if whole.length > 0, stats.lineBreak == 10, text.character(at: NSMaxRange(whole) - 1) == 13 { whole.length -= 1 }      // CRLF
        go(to: whole, caret: column > 1 ? Places.offset(ofColumn: column, in: text.substring(with: whole)) : 0)
    }

    /// Asks for a line: its number, `line:column`, or `-1` for the last one.
    /// Find from the sidebar or the title bar; in the text and in the bar's fields they do it themselves.
    @objc override func performTextFinderAction(_ sender: Any?) { find.act((sender as? NSMenuItem)?.tag ?? 1) }
    @objc func goToLine(_ sender: Any?) {
        window?.ask("Go to Line", hint: stats.lines.map { "1 to \($0)" } ?? "", value: stats.caretLine.map(String.init) ?? "") { [weak self] answer in
            guard let self else { return true }
            let lines = self.stats.lines ?? self.currentString().utf16.reduce(1) { $0 + ($1 == self.stats.lineBreak ? 1 : 0) }      // a big file just opened
            guard let place = Places.read(answer, lines: lines) else { return false }
            self.goTo(line: place.line, column: place.column)
            return true
        }
    }

    /// Every line of the file gets the end that was chosen in the status bar, in one step for Undo.
    @objc func changeLineEnds(_ sender: NSMenuItem) {
        guard let name = sender.representedObject as? String, document is EditorDocument, parts.textView.isEditable, !parts.textView.hasMarkedText() else { return }
        outside.rewrite(LineEnd.set(name, in: currentString()))
        useLineEnd(name)
    }
    private func useLineEnd(_ name: String) {
        guard let document = document as? EditorDocument else { return }
        document.lineEnding = (name, name == "CR" ? 13 : 10)
        statusBar.lineEndingName = name
        if stats.lineBreak != document.lineEnding.unit {        // what a line is, is another thing for the counts and the line numbers now
            stats.lineBreak = document.lineEnding.unit
            stats.reset()
            ruler.reset()
        }
        statusBar.refresh()
    }
    /// Undo and Redo can bring other line ends back: the first one of the text decides, as when a file is opened.
    @objc private func undone() {
        let ns = parts.textView.textStorage?.mutableString ?? "", first = ns.rangeOfCharacter(from: CharacterSet(charactersIn: "\r\n")).location
        guard first != NSNotFound else { return }
        let name = ns.character(at: first) == 10 ? "LF" : first + 1 < ns.length && ns.character(at: first + 1) == 10 ? "CRLF" : "CR"
        if name != (document as? EditorDocument)?.lineEnding.name { useLineEnd(name) }
    }

    /// The caret goes to the start of some characters, or as far into them as `caret` says, in the middle of the view, and they flash once.
    private func go(to whole: NSRange, caret: Int = 0) {
        let tv = parts.textView
        tv.setSelectedRange(NSRange(location: whole.location + caret, length: 0))
        tv.scrollRangeToVisible(tv.selectedRange())
        tv.centerSelectionInVisibleArea(nil)
        window?.makeFirstResponder(tv)
        if window?.isVisible == true, whole.length > 0 { tv.showFindIndicator(for: whole) }
    }

    override func showWindow(_ sender: Any?) {
        if window?.isVisible == false { window?.stepAside() }
        super.showWindow(sender)
        window?.makeFirstResponder(parts.textView)
    }

    @objc func toggleLineNumbers(_ sender: Any?) {
        Settings.set("lineNumbers", Settings.flag("lineNumbers") ? 0 : 1)
    }

    @objc func toggleStatusBar(_ sender: Any?) {
        Settings.set("statusBar", Settings.flag("statusBar") ? 0 : 1)
    }

    /// Save, run pdfmd, show the PDF: of this file, a part of a longer document too, or with Shift of the whole document it belongs to.
    @objc func buildDocument(_ sender: Any?) { builder.request() }
    @objc func buildWholeDocument(_ sender: Any?) { builder.request(whole: true) }
    @objc func printPDF(_ sender: Any?) { if let window, let pdf = studio.printable { PDFPrint.start(pdf, in: window) } }
    /// Command R, as in every window: what is on disk is shown again (text that is not saved asks first), and the preview beside it too.
    @objc func reloadFile(_ sender: Any?) {
        (document as? EditorDocument)?.diskChanged(asked: true)
        studio.reload()
    }
    @objc func showBuildLog(_ sender: Any?) { builder.showLog() }
    /// File > Export As: the item carries the id of a row of `ExportTable`.
    @objc func exportAs(_ sender: Any?) {
        guard let id = (sender as? NSMenuItem)?.representedObject as? String, let format = ExportTable.format(id) else { return }
        exporter.start(format)
    }
    @objc func togglePreview(_ sender: Any?) { studio.toggle() }
    @objc func toggleSidePanel(_ sender: Any?) { split.toggleSidebar(sender) }

    /// A command of the Insert or Format menu, by its id in the command table. Chosen again at once, it takes out what it put in.
    @objc func insertTemplate(_ sender: Any?) {
        let tv = parts.textView
        guard let id = (sender as? NSMenuItem)?.identifier?.rawValue, let command = CommandTable.shared.commands[id]?.insert, tv.isEditable, let text = tv.textStorage?.mutableString else { return }
        if id == "insert.image" { attacher.image(); return }
        if id == "insert.table" { attacher.table(); return }
        let last = lastInsert.flatMap { $0.id == id ? $0.last : nil }
        let e = Insert.edit(command, in: text, selection: tv.selectedRange(), last: last, lineEnd: tv.lineBreak(), indent: .chosen)
        tv.make(e)
        lastInsert = e.last.map { (id, $0) }
        window?.makeFirstResponder(tv)
    }
    private var lastInsert: (id: String, last: Insert.Last)?
    @objc func previewAsHTML(_ sender: Any?) { studio.setMode(pdf: false) }
    @objc func previewAsPDF(_ sender: Any?) { studio.setMode(pdf: true) }

    func validateMenuItem(_ item: NSMenuItem) -> Bool {
        if item.action == #selector(performTextFinderAction(_:)) { return FindBar.tags.contains(item.tag) }
        if item.action == #selector(showBuildLog(_:)) { return builder.hasLog }
        if item.action == #selector(nextOutsideChange(_:)) { return !outside.places.isEmpty }
        if item.action == #selector(keepOutsideChanges(_:)) || item.action == #selector(putBackOutsideChanges(_:)) { return outside.taken > 0 }
        if item.action == #selector(insertTemplate(_:)) { return parts.textView.isEditable && (document as? EditorDocument)?.lineEnding.name != "CR" }        // the rule reads lines by their line feeds
        if item.action == #selector(exportAs(_:)) {
            ExportAvailability.ensureLoaded()
            guard let format = ExportTable.format(item.representedObject as? String ?? "") else { return false }
            if let engine = format.engine, ExportAvailability.missing.contains(engine) { return false }
            return !exporter.running
        }
        if item.action == #selector(toggleSidePanel(_:)) { item.state = split.sidebarShown ? .on : .off }
        if item.action == #selector(printPDF(_:)) { return studio.printable != nil }          // no PDF yet: a build makes one
        if item.action == #selector(togglePreview(_:)) { item.title = studio.isShown ? "Hide Result" : "Show Result" }
        if item.action == #selector(previewAsHTML(_:)) { item.state = studio.isShown && !studio.showsPDF ? .on : .off; return studio.isShown }
        if item.action == #selector(previewAsPDF(_:)) { item.state = studio.isShown && studio.showsPDF ? .on : .off; return studio.isShown }
        if item.action == #selector(toggleScrollTogether(_:)) { item.state = Settings.flag("studioFollow") ? .on : .off }
        if item.action == #selector(toggleLineNumbers(_:)) { item.title = Settings.flag("lineNumbers") ? "Hide Line Numbers" : "Show Line Numbers" }
        if item.action == #selector(toggleStatusBar(_:)) { item.title = Settings.flag("statusBar") ? "Hide Status Bar" : "Show Status Bar" }
        return true
    }

    @objc func toggleScrollTogether(_ sender: Any?) {
        Settings.set("studioFollow", Settings.flag("studioFollow") ? 0 : 1)
        studio.followText(anew: true)
    }

    @objc func toggleWrap(_ sender: Any?) {
        Settings.set("wrapLines", Settings.flag("wrapLines") ? 0 : 1)   // every open window follows (settingsChanged)
    }
}

/// Opens anything the author points it at, not only the types the Info.plist names.
final class DocController: NSDocumentController {
    override func noteNewRecentDocumentURL(_ url: URL) {
        if !Settings.checking { super.noteNewRecentDocumentURL(url) }
    }

    override func openDocument(withContentsOf url: URL, display: Bool, completionHandler: @escaping (NSDocument?, Bool, Error?) -> Void) {
        super.openDocument(withContentsOf: url.resolvingSymlinksInPath(), display: display, completionHandler: completionHandler)
    }

    override var defaultType: String? { "Markdown and text" }
    override func typeForContents(of url: URL) throws -> String {
        if isPDFFile(url) { return "PDF document" }
        if isHTMLFile(url), Settings.int("htmlOpenAs") != 1 { return "HTML document" }
        return "Markdown and text"
    }
    override func documentClass(forType typeName: String) -> AnyClass? {
        switch typeName {
        case "PDF document": return PDFViewerDocument.self
        case "HTML document": return HTMLViewerDocument.self
        default: return EditorDocument.self
        }
    }
    override func beginOpenPanel(_ openPanel: NSOpenPanel, forTypes types: [String]?, completionHandler: @escaping (Int) -> Void) {
        super.beginOpenPanel(openPanel, forTypes: nil, completionHandler: completionHandler)
    }
}
