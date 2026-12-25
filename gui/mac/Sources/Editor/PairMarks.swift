import Cocoa

/// Draws the marks of `Pairs` over the visible part of the text: a light ground in the text's own colour behind both brackets, or behind the other places of the
/// selected word. A view of its own over the text, so the marks touch neither the text nor its colours nor the grounds of the live view and the find bar.
/// Settings: `markBrackets`, `markSameWords`, `pairMarkOpacity`, `bracketScanChars`.
final class PairMarks: NSView {
    private weak var tv: EditorTextView?
    /// What is marked now, in the text.
    private(set) var ranges: [NSRange] = []
    /// Where that is, in this view.
    private(set) var boxes: [NSRect] = []
    private var pending = false

    init(_ tv: EditorTextView) {
        self.tv = tv
        super.init(frame: .zero)
        isHidden = true
        tv.addSubview(self)
        let center = NotificationCenter.default
        center.addObserver(self, selector: #selector(later), name: NSTextView.didChangeSelectionNotification, object: tv)
        center.addObserver(self, selector: #selector(later), name: NSText.didChangeNotification, object: tv)
        center.addObserver(self, selector: #selector(later), name: NSView.frameDidChangeNotification, object: tv)
        if let clip = tv.enclosingScrollView?.contentView { center.addObserver(self, selector: #selector(later), name: NSView.boundsDidChangeNotification, object: clip) }
    }
    required init?(coder: NSCoder) { fatalError("not used") }
    deinit { NotificationCenter.default.removeObserver(self) }

    override var isFlipped: Bool { true }
    override func hitTest(_ point: NSPoint) -> NSView? { nil }
    override func isAccessibilityElement() -> Bool { false }

    /// Once per turn of the run loop: these notifications come in the middle of an edit, when the text may not be laid out.
    @objc func later() {
        guard !pending else { return }
        pending = true
        DispatchQueue.main.async { [weak self] in
            self?.pending = false
            self?.show()
        }
    }

    private func show() {
        guard let tv, let text = tv.textStorage?.mutableString else { return }
        let all = tv.selectedRanges.map(\.rangeValue), r = all[0], seen = tv.visibleRect
        var new: [NSRange] = []
        if all.count == 1, r.length == 0 {
            if Settings.flag("markBrackets"), let p = Pairs.bracket(in: text, at: r.location, limit: Settings.int("bracketScanChars")) { new = [p.at, p.other].map { NSRange(location: $0, length: 1) } }
        } else if all.count == 1, Settings.flag("markSameWords"), let word = Pairs.word(in: text, r) {
            new = Pairs.same(as: word, in: text, within: tv.lines(in: seen), except: r.location)
        }
        ranges = new
        boxes = new.flatMap { tv.boxes(of: $0) }.filter { $0.intersects(seen) }.map { $0.offsetBy(dx: -seen.minX, dy: -seen.minY) }
        isHidden = boxes.isEmpty
        if !isHidden { frame = seen; needsDisplay = true }
    }

    override func draw(_ dirtyRect: NSRect) {
        Palette.text.withAlphaComponent(CGFloat(min(100, max(0, Settings.number("pairMarkOpacity")))) / 100).setFill()
        for box in boxes { NSBezierPath(roundedRect: box, xRadius: 2, yRadius: 2).fill() }
    }
}

extension EditorTextView {
    /// The part of the text on the screen: its lines, or not `whole`, without what goes on beyond the edges (a line can be as long as a book).
    func lines(in seen: NSRect, whole: Bool = true) -> NSRange {
        let x = whole ? textContainerOrigin.x : max(textContainerOrigin.x, seen.minX), from = characterIndexForInsertion(at: NSPoint(x: x, y: max(textContainerOrigin.y, seen.minY))), to = characterIndexForInsertion(at: NSPoint(x: seen.maxX, y: seen.maxY))
        let part = NSRange(location: min(from, to), length: abs(to - from))
        return whole ? (textStorage?.mutableString ?? "").paragraphRange(for: part) : part
    }

    /// Where a part of the text stands, as high as its letters are.
    func boxes(of r: NSRange) -> [NSRect] {
        let origin = textContainerOrigin, letters = font.map { $0.ascender - $0.descender } ?? 0
        var out: [NSRect] = []
        func add(_ box: NSRect) { out.append(box.offsetBy(dx: origin.x, dy: origin.y).insetBy(dx: 0, dy: max(0, (box.height - letters) / 2))) }
        if let layout = textLayoutManager {
            guard let content = layout.textContentManager, let from = content.location(content.documentRange.location, offsetBy: r.location),
                  let to = content.location(from, offsetBy: r.length), let range = NSTextRange(location: from, end: to) else { return [] }
            layout.enumerateTextSegments(in: range, type: .standard, options: [.rangeNotRequired]) { _, box, _, _ in add(box); return true }
        } else if let layout = layoutManager, let container = textContainer {
            layout.enumerateEnclosingRects(forGlyphRange: layout.glyphRange(forCharacterRange: r, actualCharacterRange: nil), withinSelectedGlyphRange: NSRange(location: NSNotFound, length: 0), in: container) { box, _ in add(box) }
        }
        return out
    }
}
