import Cocoa

/// The find bar over the text: what is looked for, what stands in its place, and the list of every match. The page has the same one (js/findbar.js); what a match is
/// says `Find`. The search runs beside the window and is stopped after `findSeconds`. Settings: `findSeconds`, `findListMost`, `statusDelayMs`.
final class FindBar: NSView, NSTableViewDataSource, NSTableViewDelegate {
    /// The menu's Find items: Find, Find Next, Find Previous, Use Selection for Find, Find and Replace.
    static let tags: Set<Int> = [1, 2, 3, 7, 12]
    /// The words of the last search in any window: the next window starts with them. Not the system's find pasteboard, which other programs write to.
    private static var last = Find(), lastBy = ""

    /// A search under way; `over` is asked from another thread.
    private final class Ask {
        private let lock = NSLock(), end: Date?
        private var stopped = false, late = false
        init(seconds: Double) { end = seconds > 0 ? Date(timeIntervalSinceNow: seconds) : nil }
        func stop() { lock.lock(); stopped = true; lock.unlock() }
        func over() -> Bool {
            lock.lock(); defer { lock.unlock() }
            if let end, Date() > end { late = true }
            return stopped || late
        }
        var tooLate: Bool { lock.lock(); defer { lock.unlock() }; return late }
    }

    private weak var tv: EditorTextView?
    /// The bar needs another height.
    var changed: (() -> Void)?
    let what = FindField.make("Find"), by = FindField.make("Replace with")
    private(set) var hits: [NSRange] = []
    private(set) var busy = false
    private(set) var replacing = false
    private var problem = "", from = 0, edits = 0, ask: Ask?, pause: DispatchWorkItem?, told = ""
    private let marks: FindMarks

    private let more = NSButton(), says = NSTextField(labelWithString: ""), steps = NSSegmentedControl(), listed = NSButton(), shut = NSButton(), one = NSButton(), every = NSButton(), rule = NSBox()
    private let caseSign = FindBar.sign("Aa", "Match case"), wordSign = FindBar.sign("W", "Whole words"), regexSign = FindBar.sign(".*", "Regular expression")
    private lazy var frames = [FindFrame(what, signs: [caseSign, wordSign, regexSign]), FindFrame(by)]
    private let table = NSTableView(), scroll = NSScrollView()
    private var lines: [Int] = [], rest = 0

    private static func sign(_ title: String, _ name: String) -> NSButton {
        let b = NSButton(title: title, target: nil, action: nil)
        b.bezelStyle = .recessed; b.setButtonType(.pushOnPushOff); b.showsBorderOnlyWhileMouseInside = true; b.controlSize = .small
        b.font = .monospacedSystemFont(ofSize: 10, weight: .regular); b.toolTip = name; b.setAccessibilityLabel(name); b.refusesFirstResponder = true
        return b
    }

    init(_ tv: EditorTextView) {
        self.tv = tv
        marks = FindMarks(tv)
        super.init(frame: .zero)
        isHidden = true
        rule.boxType = .separator
        for (b, symbol, name, action) in [(more, "chevron.right", "Replace", #selector(toggleReplace(_:))), (shut, "xmark", "Close", #selector(closeIt(_:)))] {
            b.image = NSImage(systemSymbolName: symbol, accessibilityDescription: name); b.isBordered = false; b.toolTip = name; b.target = self; b.action = action
        }
        for (b, title, name, action) in [(one, "Replace", "Replace this match and go to the next", #selector(replaceOne(_:))), (every, "Replace All", "Replace every match in this file (one step for Undo)", #selector(replaceAll(_:))),
                                         (listed, "List", "List every match", #selector(toggleList(_:)))] {
            b.title = title; b.bezelStyle = b === listed ? .recessed : .rounded; b.toolTip = name; b.target = self; b.action = action
        }
        listed.setButtonType(.pushOnPushOff)
        steps.segmentCount = 2; steps.trackingMode = .momentary; steps.target = self; steps.action = #selector(step(_:))
        for (i, symbol, name) in [(0, "chevron.left", "Previous match"), (1, "chevron.right", "Next match")] { steps.setImage(NSImage(systemSymbolName: symbol, accessibilityDescription: name), forSegment: i); steps.setToolTip(name, forSegment: i); steps.setWidth(24, forSegment: i) }
        for c in [one, every, listed, steps] as [NSControl] { c.controlSize = .small; c.font = .systemFont(ofSize: NSFont.smallSystemFontSize) }
        for c in [more, shut, one, every, listed, steps] as [NSControl] { c.refusesFirstResponder = true }
        for b in [caseSign, wordSign, regexSign] { b.target = self; b.action = #selector(ruleChanged(_:)) }
        says.font = .monospacedDigitSystemFont(ofSize: NSFont.smallSystemFontSize, weight: .regular); says.alignment = .right; says.lineBreakMode = .byTruncatingTail
        let column = NSTableColumn(identifier: .init("hit")); table.addTableColumn(column); table.headerView = nil; table.rowHeight = 18; table.style = .plain; table.refusesFirstResponder = true
        table.dataSource = self; table.delegate = self; table.target = self; table.action = #selector(rowPressed(_:)); table.setAccessibilityLabel("Matches")
        scroll.documentView = table; scroll.hasVerticalScroller = true; scroll.isHidden = true
        for v in [more, says, steps, listed, shut, one, every, rule, scroll] as [NSView] { addSubview(v) }
        frames.forEach(addSubview)
        for f in [what, by] {
            f.pressed = { [weak self, weak f] key in self?.pressed(key, in: f) }
            f.finder = { [weak self] in self?.act($0) }
        }
        what.edited = { [weak self] in self?.changed?(); self?.look(move: true) }
        by.edited = { [weak self] in self?.changed?() }
        tv.finder = { [weak self] in self?.act($0) }
        let center = NotificationCenter.default
        center.addObserver(self, selector: #selector(textEdited(_:)), name: NSTextStorage.didProcessEditingNotification, object: tv.textStorage)
        center.addObserver(self, selector: #selector(selected), name: NSTextView.didChangeSelectionNotification, object: tv)
        setAccessibilityRole(.group); setAccessibilityLabel("Find")
        show()
    }
    required init?(coder: NSCoder) { fatalError("not used") }
    deinit { ask?.stop(); NotificationCenter.default.removeObserver(self) }

    // MARK: how it stands

    private var narrow: Bool { bounds.width < 480 }
    private var listRows: Int { listed.state == .on ? table.numberOfRows : 0 }
    /// 0 when it is closed.
    func height(in size: NSSize) -> CGFloat {
        guard !isHidden else { return 0 }
        let keys: CGFloat = size.width < 480 ? 26 : 0
        var h = 11 + FindFrame.height(what.rows) + keys
        if replacing { h += 5 + FindFrame.height(by.rows) + keys }
        if listRows > 0 { h += 4 + min(size.height * 0.3, CGFloat(listRows) * table.rowHeight) }
        return h
    }
    override func layout() {
        super.layout()
        let w = bounds.width, group: CGFloat = 236, right = narrow ? w - 34 : w - group - 34
        var top = bounds.height - 5
        rule.frame = NSRect(x: 0, y: 0, width: w, height: 1)
        for (i, f) in frames.enumerated() {
            f.isHidden = i == 1 && !replacing
            let mine: [NSView] = i == 0 ? [says, steps, listed, shut] : [one, every]
            if i == 1 { mine.forEach { $0.isHidden = !replacing } }
            guard !f.isHidden else { continue }
            let h = FindFrame.height(f.field.rows)
            f.frame = NSRect(x: 26, y: top - h, width: max(0, right - 6), height: h); f.needsLayout = true
            if i == 0 { more.frame = NSRect(x: 6, y: top - 20, width: 16, height: 18) }
            let y = narrow ? top - h - 24 : top - 21
            if i == 0 {
                var x = w - 8
                for v in [shut, listed, steps] as [NSView] { let s = v === shut ? NSSize(width: 16, height: 18) : v.fittingSize; x -= s.width; v.frame = NSRect(x: x, y: y + (20 - s.height) / 2, width: s.width, height: s.height); x -= 6 }
                let left = narrow ? 26 : 26 + right
                says.frame = NSRect(x: left, y: y + 2, width: max(0, x - left), height: 16)
            } else {
                var x: CGFloat = narrow ? 24 : 26 + right
                for b in [one, every] { let s = b.fittingSize; b.frame = NSRect(x: x, y: y + (20 - s.height) / 2, width: s.width, height: s.height); x += s.width + 4 }
            }
            top -= h + (narrow ? 26 : 0) + 5
        }
        scroll.isHidden = listRows == 0
        if listRows > 0 { scroll.frame = NSRect(x: 0, y: 1, width: w, height: max(0, top)); table.tableColumns[0].width = max(0, w - 20) }
    }
    override func draw(_ dirtyRect: NSRect) { NSColor.windowBackgroundColor.setFill(); bounds.fill() }

    // MARK: what it is asked

    func act(_ tag: Int) {
        switch tag {
        case 1: open(replace: false)
        case 12: open(replace: true)
        case 2: go(1)
        case 3: go(-1)
        case 7: useSelection()
        default: break
        }
    }
    private func pressed(_ key: FindField.Key, in field: FindField?) {
        switch key {
        case .next: if field === by { replaceOne(nil) } else { go(1) }
        case .previous: go(-1)
        case .close: close()
        case .other: if replacing { window?.makeFirstResponder(field === by ? what : by) }
        }
    }
    var query: Find {
        get { Find(text: what.words, regex: regexSign.state == .on, matchCase: caseSign.state == .on, word: wordSign.state == .on) }
        set { what.words = newValue.text; regexSign.state = newValue.regex ? .on : .off; caseSign.state = newValue.matchCase ? .on : .off; wordSign.state = newValue.word ? .on : .off }
    }

    /// The words of the last search stay in the field; an empty one takes the selection, when that is within a line.
    func open(replace: Bool) {
        guard let tv else { return }
        let chosen = tv.selectedRange()
        if isHidden { query = Self.last; by.words = Self.lastBy }
        isHidden = false
        from = chosen.location
        if replace { setReplacing(true) }
        if what.string.isEmpty, chosen.length > 0, let s = tv.textStorage?.mutableString.substring(with: chosen), !s.contains(where: \.isNewline) { what.words = s }
        changed?()
        window?.makeFirstResponder(what)
        what.selectAll(nil)
        look(move: false)
    }
    func close() {
        guard !isHidden else { return }
        keep()
        isHidden = true; busy = false; hits = []; marks.hits = []
        ask?.stop(); ask = nil; pause?.cancel()
        changed?()
        if let tv { window?.makeFirstResponder(tv) }
    }
    private func keep() { Self.last = query; Self.lastBy = by.words }
    @objc private func closeIt(_ sender: Any?) { close() }
    @objc private func toggleReplace(_ sender: Any?) { setReplacing(!replacing); changed?(); window?.makeFirstResponder(replacing ? by : what) }
    private func setReplacing(_ yes: Bool) { replacing = yes; more.image = NSImage(systemSymbolName: yes ? "chevron.down" : "chevron.right", accessibilityDescription: "Replace"); needsLayout = true }
    @objc private func toggleList(_ sender: Any?) { fill(); changed?(); needsLayout = true; show() }
    @objc private func ruleChanged(_ sender: Any?) { look(move: true) }
    @objc private func step(_ sender: NSSegmentedControl) { go(sender.selectedSegment == 0 ? -1 : 1) }
    private func useSelection() {
        guard let tv, tv.selectedRange().length > 0, let s = tv.textStorage?.mutableString.substring(with: tv.selectedRange()) else { return }
        var q = isHidden ? Self.last : query
        q.text = s; q.regex = false; q.word = false          // the selected words themselves are meant
        query = q; keep()
        if !isHidden { changed?(); look(move: false) }
    }

    // MARK: the search

    /// Looks again. `move`: on to the first match from where the search began (while the words are typed). `then` runs when the answer is there.
    func look(move: Bool, then: (() -> Void)? = nil) {
        pause?.cancel(); ask?.stop(); ask = nil; told = ""
        guard !isHidden, let tv, let storage = tv.textStorage else { return }
        let find = query
        guard !find.text.isEmpty else { hits = []; problem = ""; busy = false; show(); return }
        busy = true; show()
        let text = storage.mutableString.copy() as! NSString, ask = Ask(seconds: Settings.number("findSeconds"))
        self.ask = ask
        DispatchQueue.global(qos: .userInitiated).async {
            let answer = Result { try find.all(in: Find.Sheet(text), stop: ask.over).map(\.range) }
            DispatchQueue.main.async { [weak self] in
                guard let self, self.ask === ask else { return }          // a newer question is on its way
                self.ask = nil; self.busy = false
                self.take(answer, late: ask.tooLate)
                if self.listed.state == .on { self.fill(); self.changed?() }
                if move, !self.hits.isEmpty { let i = self.first(self.from); self.select(i < self.hits.count ? i : 0) }
                self.show(); then?()
            }
        }
    }
    private func take(_ answer: Result<[NSRange], Error>, late: Bool) {
        hits = []; problem = ""
        if late { problem = "Stopped after \(NumberFormatter.localizedString(from: NSNumber(value: Settings.number("findSeconds")), number: .decimal)) s" } else if let found = try? answer.get() { hits = found } else { problem = "Not a valid expression" }
    }
    /// The first match that begins at a place or later.
    private func first(_ at: Int) -> Int {
        var a = 0, b = hits.count
        while a < b { let m = (a + b) / 2; if hits[m].location < at { a = m + 1 } else { b = m } }
        return a
    }
    /// The match that is selected now.
    private var current: Int? {
        guard let r = tv?.selectedRange() else { return nil }
        let i = first(r.location)
        return i < hits.count && hits[i] == r ? i : nil
    }
    private func select(_ i: Int) { tv?.setSelectedRange(hits[i]); tv?.scrollRangeToVisible(hits[i]) }

    func go(_ step: Int) {
        if isHidden { open(replace: false); if what.string.isEmpty { return } }
        guard let tv else { return }
        guard !busy, !hits.isEmpty else { if !what.string.isEmpty { from = tv.selectedRange().location; look(move: true) }; return }
        let at = tv.selectedRange().location, n = hits.count, i = current.map { $0 + step } ?? (step > 0 ? first(at) : first(at) - 1)
        select((i + n) % n)          // past the last match on from the first
        from = hits[(i + n) % n].location
        show()
    }

    @objc func replaceOne(_ sender: Any?) {
        guard let tv, let storage = tv.textStorage, !busy, let i = current else { go(1); return }
        let sheet = Find.Sheet(storage.mutableString.copy() as! NSString), ask = Ask(seconds: Settings.number("findSeconds")), find = query
        guard let hit = try? find.all(in: sheet, from: sheet.here(hits[i].location), most: 1, stop: ask.over).first, hit.range == hits[i],
              let put = try? find.put(by.words, lineEnd: tv.lineBreak()).text(hit.match, in: sheet.text), tv.make([(hit.range, put)]) else { NSSound.beep(); return }
        from = hit.range.location + (put as NSString).length + (hit.range.length == 0 ? 1 : 0)          // an empty match is not found at its own place again
        look(move: true)
    }
    @objc func replaceAll(_ sender: Any?) {
        guard let tv, let storage = tv.textStorage, !query.text.isEmpty else { return }
        pause?.cancel(); ask?.stop()
        let find = query, by = by.words, lineEnd = tv.lineBreak(), was = edits, text = storage.mutableString.copy() as! NSString, ask = Ask(seconds: Settings.number("findSeconds"))
        self.ask = ask; busy = true
        DispatchQueue.global(qos: .userInitiated).async {
            let answer = Result { () throws -> [(range: NSRange, put: String)] in
                let sheet = Find.Sheet(text), put = try find.put(by, lineEnd: lineEnd)
                return try find.all(in: sheet, stop: ask.over).map { ($0.range, put.text($0.match, in: sheet.text)) }
            }
            DispatchQueue.main.async { [weak self] in
                guard let self, self.ask === ask else { return }
                self.ask = nil; self.busy = false
                guard !ask.tooLate, let made = try? answer.get() else { self.take(answer.map { _ in [] }, late: ask.tooLate); self.show(); return }
                guard self.edits == was else { self.look(move: false); return }                 // typed meanwhile: these places are not true any more
                if !made.isEmpty, !tv.make(made) { NSSound.beep(); return }
                self.look(move: false) { self.told = "\(Self.said(made.count)) replaced"; self.show() }
            }
        }
    }

    /// The text was edited: its matches move with it, and are looked for again after a pause.
    @objc private func textEdited(_ note: Notification) {
        guard let storage = note.object as? NSTextStorage, storage.editedMask.contains(.editedCharacters) else { return }
        edits += 1
        guard !isHidden else { return }
        let d = storage.changeInLength, old = NSRange(location: storage.editedRange.location, length: storage.editedRange.length - d)
        hits = hits.compactMap { r in NSMaxRange(r) <= old.location ? r : r.location >= NSMaxRange(old) ? NSRange(location: r.location + d, length: r.length) : nil }
        marks.hits = hits
        pause?.cancel()
        let item = DispatchWorkItem { [weak self] in self?.look(move: false) }
        pause = item
        DispatchQueue.main.asyncAfter(deadline: .now() + .milliseconds(max(0, Settings.int("statusDelayMs"))), execute: item)
    }
    @objc private func selected() { if !isHidden, !busy, !hits.isEmpty { show() } }

    // MARK: what it says

    private static func said(_ n: Int) -> String { NumberFormatter.localizedString(from: NSNumber(value: n), number: .decimal) }
    var saying: String { says.stringValue }
    private func show() {
        let n = hits.count, at = current
        frames[0].wrong = !problem.isEmpty
        for b in [caseSign, wordSign, regexSign, listed] { b.contentTintColor = b.state == .on ? .controlAccentColor : nil }
        if !busy {          // while it looks, the last answer stays
            says.stringValue = !told.isEmpty ? told : !problem.isEmpty ? problem : what.string.isEmpty ? "" : n == 0 ? "Not found" : at.map { "\(Self.said($0 + 1)) of \(Self.said(n))" } ?? "\(Self.said(n)) found"
            says.textColor = problem.isEmpty ? .secondaryLabelColor : .systemRed
            says.toolTip = problem
            if marks.hits != hits { marks.hits = hits }
            for b in [one, every] { b.isEnabled = n > 0 && tv?.isEditable == true }
            steps.isEnabled = n > 0
        }
        if listed.state == .on, let at, at < lines.count { table.selectRowIndexes([at], byExtendingSelection: false); table.scrollRowToVisible(at) } else if at == nil { table.deselectAll(nil) }
    }

    // MARK: the list

    private func fill() {
        lines = []; rest = 0
        if listed.state == .on, let text = tv?.textStorage?.mutableString {
            let shown = hits.prefix(max(0, Settings.int("findListMost")))
            var line = 1, end = 0, next = 0
            text.getLineStart(nil, end: &end, contentsEnd: nil, for: NSRange(location: 0, length: 0))
            for r in shown {          // the number of the line each stands in; the places go up, and a line is measured once
                while end <= r.location, end > 0, end < text.length || [10, 13].contains(text.character(at: end - 1)) {
                    line += 1
                    if end == text.length { end = Int.max; break }          // the empty line at the end
                    text.getLineStart(nil, end: &next, contentsEnd: nil, for: NSRange(location: end, length: 0))
                    end = next
                }
                lines.append(line)
            }
            rest = hits.count - shown.count
        }
        table.reloadData()
        needsLayout = true
    }
    func numberOfRows(in tableView: NSTableView) -> Int { lines.count + (rest > 0 ? 1 : 0) }
    func tableView(_ tableView: NSTableView, viewFor column: NSTableColumn?, row: Int) -> NSView? {
        let label = NSTextField(labelWithAttributedString: line(row))
        label.lineBreakMode = .byTruncatingTail
        return label
    }
    /// A row of the list: the line's number and the match, with some of what stands round it.
    func line(_ row: Int) -> NSAttributedString {
        let font = NSFont.monospacedDigitSystemFont(ofSize: NSFont.smallSystemFontSize, weight: .regular), dim: [NSAttributedString.Key: Any] = [.font: font, .foregroundColor: NSColor.secondaryLabelColor]
        guard row < lines.count, row < hits.count, let text = tv?.textStorage?.mutableString, NSMaxRange(hits[row]) <= text.length else { return NSAttributedString(string: "The first \(Self.said(lines.count)) of \(Self.said(hits.count))", attributes: dim) }
        let r = hits[row], out = NSMutableAttributedString(string: "\t\(lines[row])\t", attributes: dim), plain: [NSAttributedString.Key: Any] = [.font: font, .foregroundColor: NSColor.labelColor]
        var start = 0, end = 0
        text.getLineStart(&start, end: nil, contentsEnd: &end, for: NSRange(location: r.location, length: 0))
        let left = max(start, r.location - 20), stop = min(NSMaxRange(r), r.location + 80), right = max(stop, min(end, stop + 80))
        func put(_ a: Int, _ b: Int, _ how: [NSAttributedString.Key: Any]) {
            guard b > a else { return }
            let whole = text.rangeOfComposedCharacterSequences(for: NSRange(location: a, length: b - a))
            out.append(NSAttributedString(string: text.substring(with: whole).replacingOccurrences(of: "\n", with: " ").replacingOccurrences(of: "\r", with: ""), attributes: how))
        }
        if left > start { out.append(NSAttributedString(string: "…", attributes: plain)) }
        put(left, r.location, plain)
        put(r.location, stop, plain.merging([.backgroundColor: NSColor.findHighlightColor.withAlphaComponent(0.4)]) { $1 })
        put(stop, right, plain)
        let style = NSMutableParagraphStyle(); style.tabStops = [NSTextTab(textAlignment: .right, location: 38), NSTextTab(textAlignment: .left, location: 48)]; style.lineBreakMode = .byTruncatingTail
        out.addAttribute(.paragraphStyle, value: style, range: NSRange(location: 0, length: out.length))
        return out
    }
    @objc private func rowPressed(_ sender: Any?) { choose(table.clickedRow) }
    func choose(_ row: Int) {
        guard row >= 0, row < hits.count, row < lines.count, let tv else { return }
        select(row); from = hits[row].location
        window?.makeFirstResponder(tv)
        show()
    }
    func tableView(_ tableView: NSTableView, shouldSelectRow row: Int) -> Bool { row < lines.count }
    /// Stands in for a press on List under the checks.
    func list(_ yes: Bool) { listed.state = yes ? .on : .off; toggleList(nil) }
    var rows: [String] { (0..<table.numberOfRows).map { line($0).string.trimmingCharacters(in: .whitespaces) } }
}
