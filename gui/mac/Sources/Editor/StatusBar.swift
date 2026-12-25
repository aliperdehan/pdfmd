import Cocoa

/// The numbers of the status bar, worked out so that a huge file never makes a key press wait: the cheap ones (characters,
/// caret location) are read at once; the number of lines and the caret's line are counted in slices of `statusSliceChars`
/// characters, one slice per run-loop turn (a key press gets in between), after a pause of `statusDelayMs` when the text is
/// bigger than one slice. The caret's line is counted from an anchor (a position and its line number) that stays valid while
/// edits happen at or after it, so typing and moving the caret never count from the top again.
final class TextStats {
    private(set) var lines: Int?          // nil until counted
    private(set) var caretLine: Int?
    private(set) var length = 0
    private(set) var location = 0
    private var listeners: [() -> Void] = []

    /// `f` is called whenever a number changed (the status bar and the line numbers' width listen).
    func listen(_ f: @escaping () -> Void) { listeners.append(f) }
    private func changed() { listeners.forEach { $0() } }

    private weak var tv: NSTextView?
    private var anchor = (loc: 0, line: 1)
    private var generation = 0
    private var pending: DispatchWorkItem?
    var lineBreak: unichar = 10   // 13 for a file with old Mac (CR) line endings

    init(_ tv: NSTextView) {
        self.tv = tv
        if let storage = tv.textStorage {
            NotificationCenter.default.addObserver(self, selector: #selector(edited(_:)), name: NSTextStorage.didProcessEditingNotification, object: storage)
        }
        NotificationCenter.default.addObserver(self, selector: #selector(moved), name: NSTextView.didChangeSelectionNotification, object: tv)
    }

    deinit { NotificationCenter.default.removeObserver(self) }

    /// Everything is new (a file was loaded or reverted).
    func reset() {
        anchor = (0, 1)
        lines = nil
        caretLine = nil
        update()
    }

    @objc private func edited(_ note: Notification) {
        guard let storage = note.object as? NSTextStorage, storage.editedMask.contains(.editedCharacters) else { return }
        if storage.editedRange.location < anchor.loc { anchor = (0, 1) }
        lines = nil
        update()
    }

    @objc private func moved() { update() }

    private func update() {
        guard let tv, let storage = tv.textStorage else { return }
        generation += 1
        pending?.cancel()
        length = storage.length
        location = tv.selectedRange().location
        changed()
        let slice = max(1000, Settings.int("statusSliceChars"))
        if length <= slice {
            count()
        } else {
            let item = DispatchWorkItem { [weak self] in self?.count() }
            pending = item
            DispatchQueue.main.asyncAfter(deadline: .now() + .milliseconds(max(0, Settings.int("statusDelayMs"))), execute: item)
        }
    }

    /// The caret's line from the anchor, then (when the text changed) the number of lines from the caret on.
    private func count() {
        guard let tv, let storage = tv.textStorage else { return }
        let ns = storage.mutableString
        let gen = generation
        let caret = min(tv.selectedRange().location, ns.length)
        let from = min(anchor.loc, ns.length)
        let towards = { (a: Int, b: Int, done: @escaping (Int) -> Void) in
            self.newlines(in: NSRange(location: min(a, b), length: abs(b - a)), of: ns, generation: gen, done: done)
        }
        towards(from, caret) { [weak self] n in
            guard let self else { return }
            self.anchor = (caret, caret >= from ? self.anchor.line + n : self.anchor.line - n)
            self.caretLine = self.anchor.line
            self.changed()
            guard self.lines == nil else { return }
            self.newlines(in: NSRange(location: caret, length: ns.length - caret), of: ns, generation: gen) { rest in
                self.lines = self.anchor.line + rest
                self.changed()
            }
        }
    }

    /// Counts the line breaks in a range, a slice at a time; a newer edit (another generation) drops the count.
    private func newlines(in range: NSRange, of ns: NSString, generation gen: Int, done: @escaping (Int) -> Void) {
        let slice = max(1000, Settings.int("statusSliceChars"))
        var buffer = [unichar](repeating: 0, count: min(slice, max(range.length, 1)))
        var position = range.location, total = 0
        func step() {
            guard gen == self.generation else { return }
            let n = min(slice, NSMaxRange(range) - position)
            if n > 0 {
                ns.getCharacters(&buffer, range: NSRange(location: position, length: n))
                let lb = lineBreak
                var found = 0
                for i in 0..<n where buffer[i] == lb { found += 1 }
                total += found
                position += n
            }
            if position >= NSMaxRange(range) { done(total) } else { DispatchQueue.main.async(execute: step) }
        }
        step()
    }
}

/// CotEditor's status bar: counts on the left, size, encoding and line ending on the right. Every element is a setting.
final class StatusBar: NSView {
    static let items = ["statusLines", "statusCharacters", "statusLocation", "statusLine", "statusSize", "statusEncoding", "statusLineEnding"]

    private let left = NSTextField(labelWithString: "")
    private let right = NSTextField(labelWithString: "")
    private let changes = NSButton(title: "", target: nil, action: nil)
    private let rule = NSBox()
    private let numbers = NumberFormatter()
    private var stats: TextStats?
    var encodingName = "Unicode (UTF-8)"
    var lineEndingName = "LF"
    var fileURL: URL?

    override init(frame: NSRect) {
        super.init(frame: frame)
        numbers.numberStyle = .decimal
        rule.boxType = .separator
        for f in [left, right] {
            f.font = .monospacedDigitSystemFont(ofSize: 11, weight: .regular)
            f.lineBreakMode = .byTruncatingTail
            addSubview(f)
        }
        right.alignment = .right
        changes.isBordered = false
        changes.font = .monospacedDigitSystemFont(ofSize: 11, weight: .medium)
        changes.refusesFirstResponder = true
        changes.isHidden = true
        changes.target = self
        changes.action = #selector(showChanges(_:))
        changes.toolTip = "Places that another program changed in this file"
        addSubview(changes)
        addSubview(rule)
        autoresizingMask = [.width]
        applyColours()
    }

    required init?(coder: NSCoder) { fatalError("not used") }

    func attach(_ stats: TextStats) {
        self.stats = stats
        stats.listen { [weak self] in self?.refresh() }
        refresh()
    }

    /// What the bar says when there is room for all of it, in its order.
    private var parts: [(key: String, text: String, right: Bool)] = []
    /// What goes first in a narrow window: whole items, never half a word.
    private static let givesWay = ["statusLocation", "statusEncoding", "statusLineEnding", "statusCharacters", "statusSize", "statusLines", "statusLine"]

    private static func joined(_ parts: [(key: String, text: String, right: Bool)], right: Bool) -> String { parts.filter { $0.right == right }.map(\.text).joined(separator: "   ") }

    override func layout() {
        super.layout()
        func width(_ s: String) -> CGFloat { s.isEmpty ? 0 : ceil((s as NSString).size(withAttributes: [.font: left.font!]).width) + 4 }
        var shown = parts
        let counted = changes.isHidden ? 0 : changes.frame.width + 24       // the changes from outside stand between the two; the others give way to them
        for key in Self.givesWay {
            if width(Self.joined(shown, right: false)) + width(Self.joined(shown, right: true)) + counted + 36 <= bounds.width { break }
            shown.removeAll { $0.key == key }
        }
        for (label, side) in [(left, false), (right, true)] {
            let said = Self.joined(shown, right: side)
            if label.stringValue != said { label.stringValue = said }
        }
        let h = bounds.height
        rule.frame = NSRect(x: 0, y: h - 1, width: bounds.width, height: 1)
        let text: CGFloat = 15
        let y = (h - 1 - text) / 2
        let rightWidth = width(right.stringValue)
        right.frame = NSRect(x: bounds.width - rightWidth - 12, y: y, width: rightWidth, height: text)
        left.frame = NSRect(x: 12, y: y, width: max(0, bounds.width - rightWidth - counted - 36), height: text)
        if counted > 0 { changes.frame.origin = NSPoint(x: min(left.frame.minX + width(left.stringValue) + 14, right.frame.minX - changes.frame.width - 12), y: ((h - 1 - changes.frame.height) / 2).rounded()) }
    }

    static var height: CGFloat { 22 }

    /// How many places another program changed: in the middle of the bar, with the commands for them in its menu; nothing when there are none.
    var outsideChanges = 0 {
        didSet {
            guard outsideChanges != oldValue else { return }
            changes.isHidden = outsideChanges == 0
            changes.title = outsideChanges == 1 ? "1 change from outside" : "\(outsideChanges) changes from outside"
            changes.sizeToFit()
            needsLayout = true
        }
    }
    @objc private func showChanges(_ sender: NSButton) {
        let menu = NSMenu()
        for id in ["edit.nextChange", "edit.keepChanges", "edit.putBackChanges"] {
            if let title = CommandTable.shared.commands[id]?.title, let action = CommandTable.actions[id] { menu.addItem(withTitle: title, action: Selector(action.selector), keyEquivalent: "") }
        }
        menu.popUp(positioning: nil, at: NSPoint(x: 0, y: sender.bounds.maxY + 4), in: sender)
    }

    /// What there is to say, and what the two labels show of it (the checks read both).
    var texts: (left: String, right: String) { (Self.joined(parts, right: false), Self.joined(parts, right: true)) }
    var shown: (left: String, right: String) { (left.stringValue, right.stringValue) }

    func applyColours() {
        let ink = Palette.text.withAlphaComponent(0.6)
        left.textColor = ink
        changes.contentTintColor = Palette.outside
        right.textColor = ink
        needsDisplay = true
    }

    /// Drawn, not a layer's colour: a `cgColor` keeps the appearance of the moment it was asked for, so the bar stayed dark after a switch to light.
    override func draw(_ dirtyRect: NSRect) {
        Palette.background.setFill()
        bounds.fill()   // not dirtyRect: views do not clip since macOS 14, and it can be the whole window
    }

    private func number(_ n: Int?) -> String { n.map { numbers.string(from: NSNumber(value: $0)) ?? "\($0)" } ?? "…" }

    func refresh() {
        guard let stats else { return }
        parts = []
        func say(_ key: String, _ text: @autoclosure () -> String, right: Bool = false) { if Settings.flag(key) { parts.append((key, text(), right)) } }
        say("statusLines", "Lines: " + number(stats.lines))
        say("statusCharacters", "Characters: " + number(stats.length))
        say("statusLocation", "Location: " + number(stats.location))
        say("statusLine", "Line: " + number(stats.caretLine))
        if Settings.flag("statusSize"), let url = fileURL,
           let size = (try? FileManager.default.attributesOfItem(atPath: url.path))?[.size] as? Int64 {
            say("statusSize", ByteCountFormatter.string(fromByteCount: size, countStyle: .file), right: true)
        }
        say("statusEncoding", encodingName, right: true)
        say("statusLineEnding", lineEndingName, right: true)
        needsLayout = true
    }
}

func encodingDisplayName(_ e: String.Encoding) -> String {
    switch e {
    case .utf8: return "Unicode (UTF-8)"
    case .isoLatin1: return "Western (ISO Latin 1)"
    default: return String.localizedName(of: e)
    }
}

/// The line ending a file uses: the first line break decides (an empty file or one without a break is LF).
func detectLineEnding(_ data: Data) -> (name: String, unit: unichar) {
    guard let i = data.firstIndex(where: { $0 == 10 || $0 == 13 }) else { return ("LF", 10) }
    if data[i] == 10 { return ("LF", 10) }
    return (data.index(after: i) < data.endIndex && data[data.index(after: i)] == 10) ? ("CRLF", 10) : ("CR", 13)
}
