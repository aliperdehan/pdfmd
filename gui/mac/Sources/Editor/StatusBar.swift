import Cocoa

/// The numbers of the status bar, worked out so that a huge file never makes a key press wait. A text is counted in slices of `statusSliceChars` characters,
/// one slice per run-loop turn (a key press gets in between); the whole of one that is bigger than a slice after a pause of `statusDelayMs`. The caret's place
/// and the selection are counted at once when they are near: from an anchor (a position, its line and the characters before it) that stays valid while edits
/// happen at or after it, so typing and moving the caret never count from the top again.
final class TextStats {
    private(set) var lines: Int?          // nil while they are counted
    /// The whole text; the last numbers stay until the new ones are there.
    private(set) var whole: (lines: Int, words: Int, characters: Int)?
    private(set) var ends: [String] = []        // the kinds of line ends in it, `LineEnd` names
    private(set) var selected: (lines: Int, words: Int, characters: Int)?       // nil without a selection
    private(set) var caretLine: Int?
    private(set) var column: Int?         // in characters, from 1
    private(set) var before: Int?         // the characters before the caret
    private(set) var length = 0           // these two in UTF-16 units, as the text view counts
    private(set) var location = 0
    private var listeners: [() -> Void] = []

    /// `f` is called whenever a number changed (the status bar and the line numbers' width listen).
    func listen(_ f: @escaping () -> Void) { listeners.append(f) }
    private func changed() { listeners.forEach { $0() } }

    private typealias Anchor = (loc: Int, line: Int, characters: Int)
    private weak var tv: NSTextView?
    private var anchor: Anchor = (0, 1, 0), lineStart: Anchor = (0, 1, 0)       // the caret, and the start of its line: Delete changes the text before the caret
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
        (anchor, lineStart) = ((0, 1, 0), (0, 1, 0))
        (lines, whole, selected, caretLine, column, before, ends) = (nil, nil, nil, nil, nil, nil, [])
        update()
    }

    @objc private func edited(_ note: Notification) {
        guard let storage = note.object as? NSTextStorage, storage.editedMask.contains(.editedCharacters) else { return }
        if storage.editedRange.location < lineStart.loc { lineStart = (0, 1, 0) }
        if storage.editedRange.location < anchor.loc { anchor = lineStart }
        lines = nil
        update()
    }

    @objc private func moved() { update() }

    private var slice: Int { max(1000, Settings.int("statusSliceChars")) }

    private func update() {
        guard let tv, let storage = tv.textStorage else { return }
        generation += 1
        pending?.cancel()
        length = storage.length
        location = min(tv.selectedRange().location, length)
        let chosen = tv.selectedRanges.reduce(0) { $0 + $1.rangeValue.length }
        let near = abs(location - min(anchor.loc, length)) + chosen <= slice, small = length <= slice
        if near { countCaret { if small { self.countWhole() } } } else { changed() }
        if near && (small || lines != nil) { return }
        let item = DispatchWorkItem { [weak self] in
            if near { self?.countWhole() } else { self?.countCaret { self?.countWhole() } }
        }
        pending = item
        DispatchQueue.main.asyncAfter(deadline: .now() + .milliseconds(max(0, Settings.int("statusDelayMs"))), execute: item)
    }

    /// The caret's line from the anchor, its column, and the selection.
    private func countCaret(then: @escaping () -> Void) {
        guard let tv, let ns = tv.textStorage?.mutableString else { return }
        let caret = location, from = min(anchor.loc, ns.length), end = String(utf16CodeUnits: [lineBreak], count: 1)
        let parts = tv.selectedRanges.map(\.rangeValue).filter { $0.length > 0 && NSMaxRange($0) <= ns.length }
        count(NSRange(location: min(from, caret), length: abs(caret - from)), of: ns) { [weak self] moved in
            guard let self else { return }
            let way = caret >= from ? 1 : -1
            let here: Anchor = (caret, self.anchor.line + way * moved.breaks, self.anchor.characters + way * moved.characters)
            if !Counts.mayCut(ns, at: caret) { self.anchor = here }         // while an edit goes on the text view still has the old caret
            let last = ns.range(of: end, options: [.backwards, .literal], range: NSRange(location: 0, length: caret)), start = last.location == NSNotFound ? 0 : last.location + 1
            self.count(NSRange(location: start, length: caret - start), of: ns) { line in
                self.lineStart = (start, here.line, here.characters - line.characters)
                (self.caretLine, self.column, self.before) = (here.line, line.characters + 1, here.characters)
                self.countSelection(parts, of: ns, said: nil) { self.changed(); then() }
            }
        }
    }

    private func countSelection(_ parts: [NSRange], of ns: NSString, said: (lines: Int, words: Int, characters: Int)?, done: @escaping () -> Void) {
        guard let part = parts.first else { selected = said; done(); return }
        count(part, of: ns) { [weak self] c in
            guard let self else { return }
            let lines = c.breaks + (ns.character(at: NSMaxRange(part) - 1) == self.lineBreak ? 0 : 1)       // one that ends with its line's end has no line more
            self.countSelection(Array(parts.dropFirst()), of: ns, said: ((said?.lines ?? 0) + lines, (said?.words ?? 0) + c.words, (said?.characters ?? 0) + c.characters), done: done)
        }
    }

    private func countWhole() {
        guard lines == nil, let ns = tv?.textStorage?.mutableString else { return }
        count(NSRange(location: 0, length: ns.length), of: ns) { [weak self] c in
            self?.lines = c.breaks + 1
            self?.whole = (c.breaks + 1, c.words, c.characters)
            self?.ends = [("LF", c.lf), ("CRLF", c.crlf), ("CR", c.cr)].filter { $0.1 > 0 }.map(\.0)
            self?.changed()
        }
    }

    /// Counts a part of the text, a slice at a time; a newer edit or another place (another generation) drops the count.
    private func count(_ range: NSRange, of ns: NSString, done: @escaping (Counts) -> Void) {
        let gen = generation, slice = slice
        var counts = Counts(), at = range.location
        func step() {
            guard gen == self.generation else { return }
            at = counts.add(ns, range, from: at, most: slice, lineBreak: lineBreak)
            if at >= NSMaxRange(range) { done(counts) } else { DispatchQueue.main.async(execute: step) }
        }
        step()
    }
}

/// One word of the bar. Some do something when they are clicked: they are buttons for VoiceOver, too.
private final class StatusItem: NSTextField {
    var press: ((NSView) -> Void)?
    override func mouseDown(with event: NSEvent) { if let press { press(self) } else { super.mouseDown(with: event) } }
    override func accessibilityRole() -> NSAccessibility.Role? { press == nil ? super.accessibilityRole() : .button }
    override func accessibilityPerformPress() -> Bool { press?(self); return press != nil }
}

/// CotEditor's status bar: counts on the left, size, encoding and line ending on the right. Every element is a setting.
final class StatusBar: NSView {
    static let items = ["statusLines", "statusCharacters", "statusWords", "statusLocation", "statusLine", "statusColumn", "statusSize", "statusEncoding", "statusLineEnding"]

    private var views: [String: StatusItem] = [:]
    private static let font = NSFont.monospacedDigitSystemFont(ofSize: 11, weight: .regular)
    private static let gap = (("   " as NSString).size(withAttributes: [.font: font]).width).rounded()
    private let changes = NSButton(title: "", target: nil, action: nil)
    private let rule = NSBox()
    private let numbers = NumberFormatter()
    private var stats: TextStats?
    var encodingName = "Unicode (UTF-8)"
    /// What a click on it offers: the document's.
    var encodingMenu: (() -> NSMenu?)?
    var lineEndingName = "LF"
    var fileURL: URL?

    override init(frame: NSRect) {
        super.init(frame: frame)
        numbers.numberStyle = .decimal
        rule.boxType = .separator
        for key in Self.items {
            let v = StatusItem(labelWithString: "")
            v.font = Self.font
            v.lineBreakMode = .byTruncatingTail
            v.isHidden = true
            views[key] = v
            addSubview(v)
        }
        for key in ["statusLine", "statusColumn"] {
            views[key]?.press = { [weak self] _ in self?.tryToPerform(#selector(EditorWindowController.goToLine(_:)), with: nil) }
            views[key]?.toolTip = "Go to Line"
        }
        views["statusLineEnding"]?.press = { [weak self] v in self?.lineEndMenu().popUp(positioning: nil, at: NSPoint(x: 0, y: v.bounds.maxY + 4), in: v) }
        views["statusEncoding"]?.press = { [weak self] v in self?.encodingMenu?()?.popUp(positioning: nil, at: NSPoint(x: 0, y: v.bounds.maxY + 4), in: v) }
        views["statusEncoding"]?.toolTip = "Text encoding of the file"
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
    private typealias Part = (key: String, text: String, right: Bool)
    private var parts: [Part] = [], seen: [Part] = []
    /// What goes first in a narrow window: whole items, never half a word.
    private static let givesWay = ["statusLocation", "statusEncoding", "statusLineEnding", "statusCharacters", "statusSize", "statusLines", "statusColumn", "statusWords", "statusLine"]

    private static func joined(_ parts: [Part], right: Bool) -> String { parts.filter { $0.right == right }.map(\.text).joined(separator: "   ") }

    override func layout() {
        super.layout()
        func width(_ s: String) -> CGFloat { s.isEmpty ? 0 : ceil((s as NSString).size(withAttributes: [.font: Self.font]).width) + 4 }
        var kept = parts
        let counted = changes.isHidden ? 0 : changes.frame.width + 24       // the changes from outside stand between the two; the others give way to them
        for key in Self.givesWay {
            if width(Self.joined(kept, right: false)) + width(Self.joined(kept, right: true)) + counted + 36 <= bounds.width { break }
            kept.removeAll { $0.key == key }
        }
        seen = kept
        let h = bounds.height, text: CGFloat = 15, y = (h - 1 - text) / 2
        rule.frame = NSRect(x: 0, y: h - 1, width: bounds.width, height: 1)
        for (key, v) in views where !kept.contains(where: { $0.key == key }) { v.isHidden = true }
        var x: CGFloat = 12, end = bounds.width - 12
        func put(_ part: Part, _ place: (CGFloat) -> CGFloat) {
            guard let v = views[part.key] else { return }
            let w = width(part.text)
            if v.stringValue != part.text { v.stringValue = part.text }
            v.isHidden = false
            v.frame = NSRect(x: place(w), y: y, width: w, height: text)
        }
        for part in kept.reversed() where part.right { put(part) { w in end -= w; defer { end -= Self.gap - 4 }; return end } }
        for part in kept where !part.right { put(part) { w in defer { x += w + Self.gap - 4 }; return x } }
        if counted > 0 { changes.frame.origin = NSPoint(x: min(x + 6, end - changes.frame.width - 4), y: ((h - 1 - changes.frame.height) / 2).rounded()) }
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

    /// The kinds of line ends in the file, the one that new lines get first.
    private var ends: [String] { [lineEndingName] + (stats.map { $0.ends.count > 1 ? $0.ends : [] } ?? []).filter { $0 != lineEndingName } }
    /// What a click on the line ending offers: the whole file gets the one that is chosen.
    func lineEndMenu() -> NSMenu {
        let menu = NSMenu(), here = ends
        for end in LineEnd.all {
            let item = menu.addItem(withTitle: end.title, action: #selector(EditorWindowController.changeLineEnds(_:)), keyEquivalent: "")
            item.representedObject = end.name
            item.state = !here.contains(end.name) ? .off : here.count > 1 ? .mixed : .on
        }
        return menu
    }
    /// A click on an item, for the checks.
    func press(_ key: String) -> Bool { views[key].map { !$0.isHidden && $0.accessibilityPerformPress() } ?? false }

    /// What there is to say, and what the bar shows of it (the checks read both).
    var texts: (left: String, right: String) { (Self.joined(parts, right: false), Self.joined(parts, right: true)) }
    var shown: (left: String, right: String) {
        let on = seen.map { (key: $0.key, text: views[$0.key].map { $0.isHidden ? "" : $0.stringValue } ?? "", right: $0.right) }
        return (Self.joined(on, right: false), Self.joined(on, right: true))
    }

    func applyColours() {
        let ink = Palette.text.withAlphaComponent(0.6)
        views.values.forEach { $0.textColor = ink }
        changes.contentTintColor = Palette.outside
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
        let part = stats.selected
        func counted(_ all: Int?, _ chosen: Int?) -> String { number(all) + (chosen.map { " (\(number($0)))" } ?? "") }     // in brackets: what is selected
        say("statusLines", "Lines: " + counted(stats.whole?.lines, part?.lines))
        say("statusCharacters", "Characters: " + counted(stats.whole?.characters, part?.characters))
        say("statusWords", "Words: " + counted(stats.whole?.words, part?.words))
        say("statusLocation", "Location: " + number(stats.before))
        say("statusLine", "Line: " + number(stats.caretLine))
        say("statusColumn", "Column: " + number(stats.column))
        if Settings.flag("statusSize"), let url = fileURL,
           let size = (try? FileManager.default.attributesOfItem(atPath: url.path))?[.size] as? Int64 {
            say("statusSize", ByteCountFormatter.string(fromByteCount: size, countStyle: .file), right: true)
        }
        say("statusEncoding", encodingName, right: true)
        let ends = ends
        say("statusLineEnding", ends.joined(separator: " + "), right: true)
        views["statusLineEnding"]?.toolTip = ends.count > 1 ? "The lines of this file do not all end alike; choose one for all" : "Line endings of the file"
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

/// How the lines of a file end.
enum LineEnd {
    static let all: [(name: String, text: String, title: String)] = [("LF", "\n", "LF (macOS, Linux)"), ("CRLF", "\r\n", "CRLF (Windows)"), ("CR", "\r", "CR (Mac OS 9)")]
    static func text(_ name: String) -> String { all.first { $0.name == name }?.text ?? "\n" }

    /// Every line end of a text made this one.
    static func set(_ name: String, in text: String) -> String {
        let plain = text.replacingOccurrences(of: "\r\n", with: "\n").replacingOccurrences(of: "\r", with: "\n")
        return name == "LF" ? plain : plain.replacingOccurrences(of: "\n", with: Self.text(name))
    }
}

/// The line ending a file uses: the first line break decides (an empty file or one without a break is LF).
func detectLineEnding(_ data: Data) -> (name: String, unit: unichar) {
    guard let i = data.firstIndex(where: { $0 == 10 || $0 == 13 }) else { return ("LF", 10) }
    if data[i] == 10 { return ("LF", 10) }
    return (data.index(after: i) < data.endIndex && data[data.index(after: i)] == 10) ? ("CRLF", 10) : ("CR", 13)
}
