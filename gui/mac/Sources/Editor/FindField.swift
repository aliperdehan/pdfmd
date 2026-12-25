import Cocoa

/// A field of the find bar: plain text in one or more lines, with an Undo of its own (the window's belongs to the document). Return, Shift+Return and Esc go to the
/// bar; Option+Return puts a line end in.
final class FindField: NSTextView, NSTextViewDelegate {
    enum Key { case next, previous, close, other }
    var pressed: ((Key) -> Void)?
    var edited: (() -> Void)?
    /// The Find items of the menu, while a field has the keys.
    var finder: ((Int) -> Void)?
    var name = "" { didSet { setAccessibilityLabel(name) } }
    private let own = UndoManager()

    static func make(_ name: String) -> FindField {
        let storage = NSTextStorage(), layout = NSLayoutManager(), container = NSTextContainer(size: NSSize(width: CGFloat.greatestFiniteMagnitude, height: .greatestFiniteMagnitude))
        storage.addLayoutManager(layout); layout.addTextContainer(container)
        container.widthTracksTextView = false; container.lineFragmentPadding = 0
        let f = FindField(frame: .zero, textContainer: container)
        f.name = name
        f.isRichText = false; f.importsGraphics = false; f.allowsUndo = true; f.usesFindBar = false; f.usesFindPanel = false; f.isFieldEditor = false
        f.isAutomaticQuoteSubstitutionEnabled = false; f.isAutomaticDashSubstitutionEnabled = false; f.isAutomaticTextReplacementEnabled = false; f.isAutomaticSpellingCorrectionEnabled = false
        f.isContinuousSpellCheckingEnabled = false; f.smartInsertDeleteEnabled = false
        f.isHorizontallyResizable = true; f.isVerticallyResizable = true; f.maxSize = NSSize(width: CGFloat.greatestFiniteMagnitude, height: .greatestFiniteMagnitude)
        f.textContainerInset = NSSize(width: 6, height: 3)
        f.font = .monospacedSystemFont(ofSize: NSFont.smallSystemFontSize, weight: .regular)
        f.drawsBackground = false
        f.delegate = f
        return f
    }
    /// The words, with plain line ends.
    var words: String {
        get { string.replacingOccurrences(of: "\r\n", with: "\n").replacingOccurrences(of: "\r", with: "\n") }
        set { string = newValue; own.removeAllActions(); needsDisplay = true }
    }
    var rows: Int { min(6, words.reduce(1) { $0 + ($1 == "\n" ? 1 : 0) }) }
    func undoManager(for view: NSTextView) -> UndoManager? { own }

    override func didChangeText() { super.didChangeText(); needsDisplay = true; edited?() }
    override func keyDown(with event: NSEvent) {
        let flags = event.modifierFlags.intersection([.shift, .option, .command, .control])
        if !hasMarkedText(), event.keyCode == 36 || event.keyCode == 76 {
            if flags == .option { insertText("\n", replacementRange: selectedRange()); return }
            if flags.isEmpty { pressed?(.next); return }
            if flags == .shift { pressed?(.previous); return }
        }
        super.keyDown(with: event)
    }
    override func cancelOperation(_ sender: Any?) { pressed?(.close) }
    override func insertTab(_ sender: Any?) { pressed?(.other) }
    override func insertBacktab(_ sender: Any?) { pressed?(.other) }
    override func performTextFinderAction(_ sender: Any?) { finder?((sender as? NSMenuItem)?.tag ?? 1) }
    override func validateUserInterfaceItem(_ item: NSValidatedUserInterfaceItem) -> Bool {
        item.action == #selector(performTextFinderAction(_:)) ? FindBar.tags.contains(item.tag) : super.validateUserInterfaceItem(item)
    }
    override func becomeFirstResponder() -> Bool { defer { superview?.superview?.superview?.needsDisplay = true }; return super.becomeFirstResponder() }
    override func resignFirstResponder() -> Bool { defer { superview?.superview?.superview?.needsDisplay = true }; return super.resignFirstResponder() }

    override func draw(_ dirtyRect: NSRect) {
        super.draw(dirtyRect)
        guard string.isEmpty, let font else { return }
        (name as NSString).draw(at: NSPoint(x: textContainerInset.width, y: textContainerInset.height), withAttributes: [.font: font, .foregroundColor: NSColor.placeholderTextColor])
    }
}

/// The frame round a field, with the signs that stand in it.
final class FindFrame: NSView {
    let field: FindField, signs: [NSButton]
    private let scroll = NSScrollView()
    var wrong = false { didSet { needsDisplay = true } }

    init(_ field: FindField, signs: [NSButton] = []) {
        self.field = field; self.signs = signs
        super.init(frame: .zero)
        scroll.documentView = field; scroll.drawsBackground = false; scroll.borderType = .noBorder
        addSubview(scroll); signs.forEach(addSubview)
    }
    required init?(coder: NSCoder) { fatalError("not used") }
    static func height(_ rows: Int) -> CGFloat { 22 + CGFloat(rows - 1) * 14 }

    override func layout() {
        super.layout()
        var right = bounds.width - 3
        for b in signs.reversed() { let w = b.fittingSize.width; right -= w; b.frame = NSRect(x: right, y: bounds.height - 20, width: w, height: 18); right -= 1 }
        scroll.frame = NSRect(x: 1, y: 1, width: max(0, right - 2), height: bounds.height - 2)
        field.minSize = scroll.contentSize
        field.sizeToFit()
    }
    override func draw(_ dirtyRect: NSRect) {
        let focused = window?.firstResponder === field, path = NSBezierPath(roundedRect: bounds.insetBy(dx: focused ? 1 : 0.5, dy: focused ? 1 : 0.5), xRadius: 5, yRadius: 5)
        NSColor.textBackgroundColor.setFill(); path.fill()
        path.lineWidth = focused ? 2 : 1
        (wrong ? NSColor.systemRed : focused ? .keyboardFocusIndicatorColor : .separatorColor).setStroke(); path.stroke()
    }
}
