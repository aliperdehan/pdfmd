import Cocoa

/// The strip under the text, above the status bar: one sentence and what to do about it. It is there only while it has something to say
/// (the problem of a failed build), takes its room from the text instead of covering it, and never takes the keyboard. A long sentence
/// goes over at most three lines; the whole of it is in the tooltip.
final class NoticeStrip: NSView {
    struct Action {
        let title: String
        let run: () -> Void
    }

    private let icon = NSImageView()
    private let label = NSTextField(wrappingLabelWithString: "")
    private let close = NSButton()
    private let rule = NSBox()
    private var buttons: [NSButton] = []
    private var actions: [Action] = []
    /// Called when the strip appears, goes away or needs another height: the window lays its parts out again.
    var changed: (() -> Void)?

    override init(frame: NSRect) {
        super.init(frame: frame)
        rule.boxType = .separator
        label.font = .systemFont(ofSize: NSFont.smallSystemFontSize)
        label.isSelectable = false
        label.maximumNumberOfLines = 3
        label.lineBreakMode = .byWordWrapping
        label.cell?.truncatesLastVisibleLine = true
        close.image = NSImage(systemSymbolName: "xmark", accessibilityDescription: "Close")
        close.isBordered = false
        close.refusesFirstResponder = true
        close.toolTip = "Close"
        close.target = self
        close.action = #selector(closeIt(_:))
        for v in [rule, icon, label, close] as [NSView] { addSubview(v) }
        autoresizingMask = [.width]
        isHidden = true
        applyColours()
    }

    required init?(coder: NSCoder) { fatalError("not used") }

    func applyColours() {
        label.textColor = Palette.text
        close.contentTintColor = Palette.text.withAlphaComponent(0.6)
        needsDisplay = true
    }

    /// Drawn, not a layer's colour: a `cgColor` keeps the appearance of the moment it was asked for, whatever the window changes to.
    override func draw(_ dirtyRect: NSRect) {
        Palette.background.setFill()
        bounds.fill()   // not dirtyRect: views do not clip since macOS 14, and it can be the whole window
    }

    /// What it says and offers (the smoke test reads both).
    var text: String { label.stringValue }
    var titles: [String] { buttons.map(\.title) }

    func show(_ text: String, whole: String? = nil, symbol: String = "exclamationmark.triangle.fill", tint: NSColor = .systemRed, actions: [Action]) {
        label.stringValue = text
        label.toolTip = whole ?? text
        icon.image = NSImage(systemSymbolName: symbol, accessibilityDescription: nil)
        icon.contentTintColor = tint
        buttons.forEach { $0.removeFromSuperview() }
        self.actions = actions
        buttons = actions.enumerated().map { index, action in
            let b = NSButton(title: action.title, target: self, action: #selector(pressed(_:)))
            b.controlSize = .small
            b.font = .systemFont(ofSize: NSFont.smallSystemFontSize)
            b.bezelStyle = .rounded
            b.refusesFirstResponder = true   // the keyboard stays in the text
            b.tag = index
            b.sizeToFit()
            addSubview(b)
            return b
        }
        isHidden = false
        needsLayout = true
        changed?()
    }

    func hide() {
        guard !isHidden else { return }
        isHidden = true
        changed?()
    }

    @objc private func closeIt(_ sender: Any?) { hide() }
    @objc func pressed(_ sender: NSButton) { if actions.indices.contains(sender.tag) { actions[sender.tag].run() } }
    /// For the smoke test: what a click on the button does.
    func press(_ title: String) { if let b = buttons.first(where: { $0.title == title }) { pressed(b) } }

    private static let margin: CGFloat = 12, gap: CGFloat = 8, iconWidth: CGFloat = 16, padding: CGFloat = 7

    /// The room the sentence has beside the icon and the buttons.
    private func labelWidth(_ width: CGFloat) -> CGFloat {
        let taken = buttons.reduce(0) { $0 + $1.frame.width + Self.gap } + Self.iconWidth * 2 + Self.gap * 2 + Self.margin * 2
        return max(80, width - taken)
    }

    private func labelHeight(_ width: CGFloat) -> CGFloat {
        ceil(label.cell?.cellSize(forBounds: NSRect(x: 0, y: 0, width: labelWidth(width), height: 10_000)).height ?? 16)
    }

    func height(for width: CGFloat) -> CGFloat {
        isHidden ? 0 : max(labelHeight(width), buttons.map(\.frame.height).max() ?? 0) + Self.padding * 2
    }

    override func layout() {
        super.layout()
        let h = bounds.height
        rule.frame = NSRect(x: 0, y: h - 1, width: bounds.width, height: 1)
        func middle(_ size: NSSize, x: CGFloat) -> NSRect { NSRect(x: x, y: ((h - size.height) / 2).rounded(), width: size.width, height: size.height) }
        icon.frame = middle(NSSize(width: Self.iconWidth, height: Self.iconWidth), x: Self.margin)
        var x = bounds.width - Self.margin - Self.iconWidth
        close.frame = middle(NSSize(width: Self.iconWidth, height: Self.iconWidth), x: x)
        for b in buttons.reversed() {
            x -= Self.gap + b.frame.width
            b.frame = middle(b.frame.size, x: x)
        }
        label.frame = middle(NSSize(width: labelWidth(bounds.width), height: labelHeight(bounds.width)), x: Self.margin + Self.iconWidth + Self.gap)
    }
}
