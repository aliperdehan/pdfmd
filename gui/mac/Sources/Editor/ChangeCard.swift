import Cocoa

/// The other version of some lines, under them in the text: a sentence, two buttons and the lines themselves, which can be selected and copied. A long one scrolls in itself.
final class ChangeCard: NSView {
    private let label = NSTextField(labelWithString: "")
    /// Whether its place had no lines when it was made: its words say so.
    var gone = false
    private let scroll = Lines()
    private let text: NSTextView
    private var buttons: [NSButton] = []
    private var runs: [() -> Void] = []
    private let tint: () -> NSColor
    private static let padding: CGFloat = 10, header: CGFloat = 30
    /// From its left edge to its words: they stand under those of the text.
    private let indent: CGFloat

    override var isFlipped: Bool { true }

    init(_ says: String, lines: [String], indent: CGFloat, tint: @escaping () -> NSColor, actions: [(String, String, () -> Void)]) {
        let storage = NSTextStorage(), layout = NSLayoutManager(), container = NSTextContainer(size: NSSize(width: 100, height: CGFloat.greatestFiniteMagnitude))
        storage.addLayoutManager(layout)
        layout.addTextContainer(container)
        text = NSTextView(frame: .zero, textContainer: container)
        self.tint = tint
        self.indent = indent
        super.init(frame: .zero)
        label.stringValue = says
        label.font = .systemFont(ofSize: NSFont.smallSystemFontSize, weight: .medium)
        label.lineBreakMode = .byTruncatingTail
        text.string = lines.joined(separator: "\n")
        text.isEditable = false
        text.isRichText = false
        text.drawsBackground = false
        text.isVerticallyResizable = true
        text.maxSize = NSSize(width: CGFloat.greatestFiniteMagnitude, height: CGFloat.greatestFiniteMagnitude)
        text.textContainerInset = .zero
        container.widthTracksTextView = true
        container.lineFragmentPadding = 0
        scroll.documentView = text
        scroll.drawsBackground = false
        scroll.hasVerticalScroller = true
        scroll.autohidesScrollers = true
        scroll.verticalScrollElasticity = .none
        scroll.isHidden = lines.isEmpty
        addSubview(label)
        addSubview(scroll)
        for (title, help, run) in actions {
            let b = NSButton(title: title, target: self, action: #selector(pressed(_:)))
            b.controlSize = .small
            b.font = .systemFont(ofSize: NSFont.smallSystemFontSize)
            b.bezelStyle = .rounded
            b.refusesFirstResponder = true      // the keyboard stays in the text
            b.toolTip = help
            b.tag = runs.count
            b.sizeToFit()
            runs.append(run)
            buttons.append(b)
            addSubview(b)
        }
        applyColours()
    }

    required init?(coder: NSCoder) { fatalError("not used") }

    var font = editorFont()                     // the text's own, which Zoom In makes larger
    func applyColours() {
        text.font = font
        text.textColor = Palette.text
        text.selectedTextAttributes = [.backgroundColor: Palette.selection ?? .selectedTextBackgroundColor]
        label.textColor = Palette.text.withAlphaComponent(0.75)
        needsDisplay = true
    }

    /// What it says and offers (the checks read it), and a click on one of its buttons.
    var says: (sentence: String, lines: String, buttons: [String]) { (label.stringValue, text.string, buttons.map(\.title)) }
    func press(_ title: String) { if let b = buttons.first(where: { $0.title == title }) { pressed(b) } }
    @objc private func pressed(_ sender: NSButton) { runs[sender.tag]() }

    private func textHeight(_ width: CGFloat) -> CGFloat {
        guard !scroll.isHidden, let container = text.textContainer, let layout = text.layoutManager else { return 0 }
        text.setFrameSize(NSSize(width: max(40, width - indent - Self.padding), height: text.frame.height))      // the container follows the view
        layout.ensureLayout(for: container)
        return ceil(layout.usedRect(for: container).height)
    }

    /// The height it wants in a width: its lines as they wrap there, at most `outsideCardLines` rows of them.
    func height(for width: CGFloat) -> CGFloat {
        let rows = CGFloat(max(1, Settings.number("outsideCardLines"))), row = text.layoutManager?.defaultLineHeight(for: font) ?? 16
        let lines = min(textHeight(width), ceil(rows * row))
        return Self.header + (lines > 0 ? lines + Self.padding : 0)
    }

    override func layout() {
        super.layout()
        var x = bounds.width - Self.padding
        for b in buttons.reversed() {
            x -= b.frame.width
            b.frame.origin = NSPoint(x: x, y: ((Self.header - b.frame.height) / 2).rounded())
            x -= 6
        }
        label.frame = NSRect(x: indent - 2, y: ((Self.header - label.intrinsicContentSize.height) / 2).rounded(), width: max(0, x - indent), height: label.intrinsicContentSize.height)
        scroll.frame = NSRect(x: indent, y: Self.header - 2, width: max(0, bounds.width - indent - Self.padding), height: max(0, bounds.height - Self.header - Self.padding + 4))
        text.frame.size.width = scroll.contentSize.width
    }

    override func draw(_ dirtyRect: NSRect) {
        let shape = NSBezierPath(roundedRect: bounds.insetBy(dx: 0.5, dy: 0.5), xRadius: 6, yRadius: 6)
        Palette.background.setFill()
        shape.fill()
        tint().withAlphaComponent(0.08).setFill()
        shape.fill()
        tint().withAlphaComponent(0.35).setStroke()
        shape.stroke()
    }

    override func resetCursorRects() { addCursorRect(bounds, cursor: .arrow) }
    /// The wheel over a card that shows all its lines scrolls the text around it.
    private final class Lines: NSScrollView {
        override func scrollWheel(with event: NSEvent) {
            if (documentView?.frame.height ?? 0) > contentSize.height + 0.5 { super.scrollWheel(with: event) } else { nextResponder?.scrollWheel(with: event) }
        }
    }
    /// A click beside the buttons is not a click into the text under the card.
    override func mouseDown(with event: NSEvent) {}
}

/// The sign of a changed place: a light ground over its lines and a bar at their left edge, which is what can be clicked; the rest lets every click through to the text.
/// Lines that were taken out have a short line where they stood.
final class ChangeSign: NSView {
    var tint: () -> NSColor = { .controlAccentColor }
    var gone = false { didSet { needsDisplay = true } }
    var pressed: (() -> Void)?
    /// As wide as the text's own margin (`textContainerInset`), so that no letter lies under it.
    static let clickWidth: CGFloat = 10

    override var isFlipped: Bool { true }

    override func hitTest(_ point: NSPoint) -> NSView? {
        let p = superview.map { convert(point, from: $0) } ?? point
        return bounds.contains(p) && p.x < Self.clickWidth ? self : nil
    }
    override func mouseDown(with event: NSEvent) { pressed?() }
    override func resetCursorRects() { addCursorRect(NSRect(x: 0, y: 0, width: Self.clickWidth, height: bounds.height), cursor: .pointingHand) }

    override func draw(_ dirtyRect: NSRect) {
        let c = tint()
        if gone {       // a wedge at the edge and a line as wide as the text
            let y = bounds.midY, wedge = NSBezierPath()
            wedge.move(to: NSPoint(x: 1, y: y - 4)); wedge.line(to: NSPoint(x: 8, y: y)); wedge.line(to: NSPoint(x: 1, y: y + 4)); wedge.close()
            c.setFill(); wedge.fill()
            c.withAlphaComponent(0.4).setFill()
            NSRect(x: Self.clickWidth, y: y - 0.5, width: max(0, bounds.width - Self.clickWidth), height: 1).fill()
            return
        }
        c.withAlphaComponent(CGFloat(min(100, max(0, Settings.number("outsideMarkOpacity"))) / 100)).setFill()
        bounds.fill(using: .sourceOver)
        c.setFill()
        NSBezierPath(roundedRect: NSRect(x: 2, y: 1, width: 3, height: max(0, bounds.height - 2)), xRadius: 1.5, yRadius: 1.5).fill()
    }

    override func isAccessibilityElement() -> Bool { true }
    override func accessibilityRole() -> NSAccessibility.Role? { .button }
    override func accessibilityPerformPress() -> Bool { pressed?(); return true }
}
