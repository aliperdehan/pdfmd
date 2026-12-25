import Cocoa

/// Draws the matches of the find bar over the visible part of the text, the selected one with a frame. A view of its own, as `PairMarks` is.
final class FindMarks: NSView {
    private weak var tv: EditorTextView?
    /// Every match, in the order of the text.
    var hits: [NSRange] = [] { didSet { later() } }
    /// Where those on the screen stand, in this view.
    private(set) var boxes: [NSRect] = []
    private var now: [NSRect] = [], pending = false

    init(_ tv: EditorTextView) {
        self.tv = tv
        super.init(frame: .zero)
        isHidden = true
        tv.addSubview(self)
        let center = NotificationCenter.default
        for name in [NSTextView.didChangeSelectionNotification, NSText.didChangeNotification, NSView.frameDidChangeNotification] { center.addObserver(self, selector: #selector(later), name: name, object: tv) }
        if let clip = tv.enclosingScrollView?.contentView { center.addObserver(self, selector: #selector(later), name: NSView.boundsDidChangeNotification, object: clip) }
    }
    required init?(coder: NSCoder) { fatalError("not used") }
    deinit { NotificationCenter.default.removeObserver(self) }
    override var isFlipped: Bool { true }
    override func hitTest(_ point: NSPoint) -> NSView? { nil }
    override func isAccessibilityElement() -> Bool { false }

    /// The first match that ends at a place or later.
    static func first(_ hits: [NSRange], endingAt at: Int) -> Int {
        var a = 0, b = hits.count
        while a < b { let m = (a + b) / 2; if NSMaxRange(hits[m]) < at { a = m + 1 } else { b = m } }
        return a
    }

    @objc func later() {
        guard !pending, !(hits.isEmpty && isHidden) else { return }
        pending = true
        DispatchQueue.main.async { [weak self] in self?.pending = false; self?.show() }
    }
    private func show() {
        guard let tv, let text = tv.textStorage?.mutableString, !hits.isEmpty else { boxes = []; now = []; isHidden = true; return }
        let seen = tv.visibleRect, part = tv.lines(in: seen, whole: false), chosen = tv.selectedRange()
        boxes = []; now = []
        var i = Self.first(hits, endingAt: part.location)
        while i < hits.count, hits[i].location <= NSMaxRange(part) {
            let r = hits[i]; i += 1
            guard r.length > 0, NSMaxRange(r) <= text.length else { continue }
            let there = tv.boxes(of: r).filter { $0.intersects(seen) }.map { $0.offsetBy(dx: -seen.minX, dy: -seen.minY) }
            if r == chosen { now += there }
            boxes += there
        }
        isHidden = boxes.isEmpty
        if !isHidden { frame = seen; needsDisplay = true }
    }
    override func draw(_ dirtyRect: NSRect) {
        NSColor.findHighlightColor.withAlphaComponent(0.28).setFill()
        for box in boxes { NSBezierPath(roundedRect: box, xRadius: 2, yRadius: 2).fill() }
        NSColor.controlAccentColor.setStroke()
        for box in now { let p = NSBezierPath(roundedRect: box.insetBy(dx: -1, dy: -1), xRadius: 3, yRadius: 3); p.lineWidth = 1.5; p.stroke() }
    }
}
