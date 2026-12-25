import Cocoa

/// The line numbers in the margin (CotEditor's, and what every code editor has): a vertical ruler beside the text. Only the
/// visible lines are numbered. The number of the first visible line is counted from an anchor (a position and its line
/// number) that is kept between draws, so scrolling by a screen or typing never counts from the top again; a jump far
/// away counts the distance once (about a millisecond per megabyte). A wrapped line is numbered once, on its first row.
/// Every number that changes the look is a setting (`lineNumbers`, `lineNumberMinDigits`, `lineNumberSizeDelta`,
/// `lineNumberOpacity`, `lineNumberPadding`, `lineNumberSeparator`, `color.lineNumbers`). A press on a number selects its line, a drag goes on over the lines.
final class LineNumberRuler: NSRulerView {
    /// One numbered row: the line number, where its text's baseline is (text view coordinates) and where its paragraph starts.
    struct Row: Equatable {
        let line: Int
        let baseline: CGFloat
        let location: Int
    }

    private weak var tv: EditorTextView?
    private let stats: TextStats
    private var anchor = (loc: 0, line: 1)
    private var label = NSFont.monospacedDigitSystemFont(ofSize: 11, weight: .regular)

    init(scroll: NSScrollView, textView: EditorTextView, stats: TextStats) {
        self.tv = textView
        self.stats = stats
        super.init(scrollView: scroll, orientation: .verticalRuler)
        clientView = textView
        let center = NotificationCenter.default
        if let storage = textView.textStorage {
            center.addObserver(self, selector: #selector(edited(_:)), name: NSTextStorage.didProcessEditingNotification, object: storage)
        }
        center.addObserver(self, selector: #selector(redraw), name: NSTextView.didChangeSelectionNotification, object: textView)
        // A scroll is drawn by copying what was on screen and drawing only the strip that appeared; the numbers must not be
        // copied (they would be stale and cut), so every scroll, and every change of the text view's size (TextKit 2 settles
        // its estimated line heights while the text is drawn), invalidates the whole margin.
        scroll.contentView.postsBoundsChangedNotifications = true
        center.addObserver(self, selector: #selector(redraw), name: NSView.boundsDidChangeNotification, object: scroll.contentView)
        textView.postsFrameChangedNotifications = true
        center.addObserver(self, selector: #selector(redraw), name: NSView.frameDidChangeNotification, object: textView)
        stats.listen { [weak self] in self?.fitLater() }
        applySettings()
    }

    required init(coder: NSCoder) { fatalError("not used") }

    deinit { NotificationCenter.default.removeObserver(self) }

    @objc private func redraw() { setNeedsDisplay(bounds) }

    @objc private func edited(_ note: Notification) {
        guard let storage = note.object as? NSTextStorage, storage.editedMask.contains(.editedCharacters) else { return }
        held = nil
        if storage.editedRange.location < anchor.loc { anchor = (0, 1) }
        fitLater()
        needsDisplay = true
    }

    /// The font, colours and width again (a setting changed, or the text was replaced).
    func applySettings() {
        let base = tv?.font ?? editorFont()
        let size = max(6, base.pointSize - CGFloat(Settings.number("lineNumberSizeDelta")))
        label = NSFont(descriptor: base.fontDescriptor, size: size) ?? NSFont.monospacedDigitSystemFont(ofSize: size, weight: .regular)
        fit()
        needsDisplay = true
    }

    /// The text was replaced: nothing of the old anchor is valid.
    func reset() {
        anchor = (0, 1)
        held = nil
        fit()
        needsDisplay = true
    }

    private var padding: CGFloat { CGFloat(max(0, Settings.number("lineNumberPadding"))) }

    /// Changing the width lays the text out again, which is not allowed while the text storage is still being edited (the
    /// notifications that call this arrive in the middle of an edit): so it is done a moment later, once per burst.
    private var fitPending = false
    private func fitLater() {
        guard !fitPending else { return }
        fitPending = true
        DispatchQueue.main.async { [weak self] in
            self?.fitPending = false
            self?.fit()
        }
    }

    /// The width follows the number of digits of the last line (once it is counted), never fewer than `lineNumberMinDigits`.
    private func fit() {
        let digits = max(Settings.int("lineNumberMinDigits"), String(stats.lines ?? 0).count)
        let digitWidth = ("0" as NSString).size(withAttributes: [.font: label]).width
        let width = ceil(CGFloat(digits) * digitWidth + 2 * padding)
        if abs(ruleThickness - width) > 0.5 { ruleThickness = width }
    }

    // MARK: which lines are on the screen

    private func newlines(in range: NSRange, of ns: NSString) -> Int {
        var buffer = [unichar](repeating: 0, count: min(1 << 16, max(range.length, 1)))
        var position = range.location, total = 0
        var afterCR = position > 0 && ns.character(at: position - 1) == 13
        while position < NSMaxRange(range) {
            let n = min(buffer.count, NSMaxRange(range) - position)
            ns.getCharacters(&buffer, range: NSRange(location: position, length: n))
            for i in 0..<n {
                let unit = buffer[i]
                if unit == 13 || (unit == 10 && !afterCR) { total += 1 }
                afterCR = unit == 13
            }
            position += n
        }
        return total
    }

    /// The line number of the paragraph that starts at `loc`, counted from the anchor (which moves there).
    private func lineNumber(at loc: Int, of ns: NSString) -> Int {
        let from = min(anchor.loc, ns.length), to = min(loc, ns.length)
        let n = newlines(in: NSRange(location: min(from, to), length: abs(to - from)), of: ns)
        let line = to >= from ? anchor.line + n : anchor.line - n
        anchor = (to, line)
        return line
    }

    /// The numbered rows now on the screen, top to bottom. This is what is drawn (and what the smoke test checks).
    func visibleRows() -> [Row] {
        guard let tv, let storage = tv.textStorage else { return [] }
        let ns = storage.mutableString
        let origin = tv.textContainerOrigin
        let rect = tv.visibleRect.offsetBy(dx: -origin.x, dy: -origin.y)
        let look = tv.look, raise = look?.raise ?? 0, ascent = look?.baseline ?? (tv.font ?? label).ascender
        var rows: [Row] = []
        func add(_ location: Int, _ baseline: CGFloat) {
            rows.append(Row(line: lineNumber(at: location, of: ns), baseline: baseline + origin.y, location: location))
        }
        if let tlm = tv.textLayoutManager, let tcm = tlm.textContentManager {   // TextKit 2
            // asked of the scroll position, like the highlighter does (the layout controller's viewport lags behind a scroll)
            let start = tlm.fragment(near: rect.minY)?.rangeInElement.location ?? tcm.documentRange.location
            var stoppedEarly = false
            var last: (maxY: CGFloat, lastBaseline: CGFloat)?   // the last fragment's bottom, and where its last line's baseline is
            tlm.enumerateTextLayoutFragments(from: start, options: [.ensuresLayout]) { fragment in
                let frame = fragment.layoutFragmentFrame
                if frame.minY > rect.maxY { stoppedEarly = true; return false }
                let location = tcm.offset(from: tcm.documentRange.location, to: fragment.rangeInElement.location)
                if let line = fragment.textLineFragments.first {
                    add(location, frame.minY + line.typographicBounds.minY + line.glyphOrigin.y - raise)
                    let end = fragment.textLineFragments.last ?? line   // the empty last line is part of the last fragment's frame
                    last = (frame.maxY, frame.minY + end.typographicBounds.minY + end.glyphOrigin.y - raise)
                }
                return true
            }
            // the empty last line after a final line break (or the only line of an empty text) has no fragment of its own
            let endsInBreak = ns.length == 0 || ns.paragraphRange(for: NSRange(location: ns.length, length: 0)).location == ns.length
            if endsInBreak, !stoppedEarly, rows.last?.location != ns.length {
                let baseline = last?.lastBaseline ?? ascent
                if baseline - ascent <= rect.maxY, baseline + ascent >= rect.minY { add(ns.length, baseline) }
            }
        } else if let lm = tv.layoutManager, let container = tv.textContainer {   // TextKit 1
            let glyphs = lm.glyphRange(forBoundingRect: rect, in: container)
            lm.enumerateLineFragments(forGlyphRange: glyphs) { lineRect, used, _, glyphRange, _ in
                let chars = lm.characterRange(forGlyphRange: glyphRange, actualGlyphRange: nil)
                guard chars.location <= ns.length, ns.paragraphRange(for: NSRange(location: chars.location, length: 0)).location == chars.location else { return }
                let empty = [10, 13].contains(ns.character(at: chars.location))     // the place of a line break alone is the bottom of its line
                add(chars.location, empty ? used.minY + ascent : lineRect.minY + lm.location(forGlyphAt: glyphRange.location).y)
            }
            let extra = lm.extraLineFragmentRect
            if extra.height > 0, extra.intersects(rect) {   // the empty last line after a final line break
                add(ns.length, extra.minY + ascent)
            }
        }
        // the anchor stays at the first row, so the next scroll by a little counts a little
        if let first = rows.first { anchor = (first.location, first.line) }
        return rows
    }

    // MARK: a press selects a line

    /// The line a selection was begun at, while it stands: a drag, or a press with Shift, goes on from it.
    private var held: NSRange?

    /// The line beside a height in the text view, with its line end; above the text it is the first, below it the last.
    private func line(at height: CGFloat, of tv: EditorTextView, _ ns: NSString) -> NSRange {
        let origin = tv.textContainerOrigin, at = tv.characterIndexForInsertion(at: NSPoint(x: origin.x, y: max(origin.y, height)))    // TextKit 2 knows no place above the text
        return ns.paragraphRange(for: NSRange(location: min(at, ns.length), length: 0))
    }

    /// The button went down beside `height`. With `extending` the selection goes on to that line: from where it was begun, or,
    /// when it was made in the text, from its end that is farther away.
    func press(at height: CGFloat, extending: Bool = false) {
        guard let tv, let ns = tv.textStorage?.mutableString else { return }
        let line = line(at: height, of: tv, ns), was = tv.selectedRange()
        if !extending { held = line } else {
            let stands = held.map { NSUnionRange(was, $0) == was && (was.location == $0.location || NSMaxRange(was) == NSMaxRange($0)) } ?? false
            if !stands { held = ns.paragraphRange(for: NSRange(location: line.location < was.location ? max(was.location, NSMaxRange(was) - 1) : was.location, length: 0)) }
        }
        drag(to: height)
    }

    /// The selection reaches from the line that is held to the one beside `height`.
    func drag(to height: CGFloat) {
        guard let tv, let ns = tv.textStorage?.mutableString, let held else { return }
        let all = NSUnionRange(held, line(at: height, of: tv, ns))
        if tv.selectedRanges != [NSValue(range: all)] { tv.setSelectedRange(all) }
    }

    /// How often the text goes on scrolling while the pointer is held above or below it, in seconds.
    private static let scrollEvery = 0.05

    override func mouseDown(with event: NSEvent) {
        guard let tv, let window else { return }
        window.makeFirstResponder(tv)
        func height(_ e: NSEvent) -> CGFloat { tv.convert(e.locationInWindow, from: nil).y }
        press(at: height(event), extending: event.modifierFlags.contains(.shift))
        NSEvent.startPeriodicEvents(afterDelay: Self.scrollEvery, withPeriod: Self.scrollEvery)
        defer { NSEvent.stopPeriodicEvents() }
        var last = event
        while let next = window.nextEvent(matching: [.leftMouseDragged, .leftMouseUp, .periodic]), next.type != .leftMouseUp {
            if next.type == .leftMouseDragged { last = next } else {
                // the pointer is left of the text, which must not scroll it sideways: only its height counts
                let seen = tv.convert(tv.visibleRect, to: nil), at = NSPoint(x: seen.midX, y: last.locationInWindow.y)
                guard !seen.contains(at), let e = NSEvent.mouseEvent(with: .leftMouseDragged, location: at, modifierFlags: [], timestamp: last.timestamp, windowNumber: last.windowNumber,
                                                                      context: nil, eventNumber: 0, clickCount: 1, pressure: 1), tv.autoscroll(with: e) else { continue }
            }
            drag(to: height(last))
        }
    }

    // MARK: drawing

    override func drawHashMarksAndLabels(in rect: NSRect) {
        Palette.background.setFill()
        bounds.fill()
        guard let tv, let ns = tv.textStorage?.mutableString else { return }
        let rows = visibleRows()
        let caret = ns.paragraphRange(for: NSRange(location: min(tv.selectedRange().location, ns.length), length: 0)).location
        let dim = Palette.lineNumbers ?? Palette.text.withAlphaComponent(CGFloat(min(100, max(0, Settings.number("lineNumberOpacity")))) / 100)
        if Settings.flag("lineNumberSeparator") {
            let one = 1 / max(1, window?.backingScaleFactor ?? 1)
            NSColor.separatorColor.setFill()
            NSRect(x: bounds.maxX - one, y: bounds.minY, width: one, height: bounds.height).fill()
        }
        for row in rows {
            let ink = row.location == caret ? Palette.text : dim
            let text = NSAttributedString(string: String(row.line), attributes: [.font: label, .foregroundColor: ink])
            let baseline = convert(NSPoint(x: 0, y: row.baseline), from: tv).y
            let y = isFlipped ? baseline - label.ascender : baseline + label.descender
            text.draw(at: NSPoint(x: bounds.width - padding - text.size().width, y: y))
        }
    }
}
