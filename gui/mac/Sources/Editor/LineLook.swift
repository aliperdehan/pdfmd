import Cocoa

/// How the lines of an editor stand: every line has the same height (`lineHeight`), with the letters in its middle, a tab goes to a stop `tabWidth` characters apart, the rows of a wrapped line start as far in as the line (`wrapIndent`; TextKit 2 only), and there is room between lines where a card stands (`OutsideChanges`).
/// Nothing of it is stored in the text: TextKit 2 asks for the look of a paragraph when it comes near the screen, so a big file costs nothing. TextKit 1 asks for each line.
final class LineLook: NSObject, NSTextContentStorageDelegate, NSTextLayoutManagerDelegate, NSLayoutManagerDelegate {
    private unowned let tv: NSTextView
    private var font: NSFont?
    private var style = NSParagraphStyle.default
    /// The height of a line; 0: each line is as high as its letters are.
    private(set) var height: CGFloat = 0
    private var tab: CGFloat = 0
    private var space: CGFloat = 0, indent = Insert.Indent()
    /// The looks of lines that start so many characters in, and the farthest of them: only when that one meets the limit does a new width of the window matter.
    private var hanging: [Int: NSParagraphStyle] = [:], farthest = 0, limit: CGFloat = 0
    /// How much higher than where TextKit 2 puts them the letters are drawn: it leaves all the room of a high line above them.
    private(set) var raise: CGFloat = 0
    /// From the top of a line to where its letters stand.
    private(set) var baseline: CGFloat = 0
    /// The room above and below the paragraph that starts at a character. Nil: no paragraph has any.
    var room: ((Int) -> (above: CGFloat, below: CGFloat))?

    init(_ tv: NSTextView) {
        self.tv = tv
        super.init()
        if let layout = tv.textLayoutManager {
            layout.delegate = self
            tv.textContentStorage?.delegate = self
        } else { tv.layoutManager?.delegate = self }
        apply()
    }

    /// The font and the settings as they are now.
    func apply() {
        let font = tv.font ?? editorFont(), factor = CGFloat(Settings.number("lineHeight")), measure = NSLayoutManager()
        let own = measure.defaultLineHeight(for: font), wanted = factor > 0 ? max(1, (own * factor).rounded()) : 0
        let one = (" " as NSString).size(withAttributes: [.font: font]).width, stops = CGFloat(Settings.int("tabWidth")) * one, most = widest()
        guard font != self.font || wanted != height || stops != tab || most != limit else { return }
        (self.font, tab, space, indent, limit, hanging, farthest) = (font, stops, one, .chosen, most, [:], 0)
        height = wanted
        raise = height > 0 ? ((height - own) / 2).rounded(.down) : 0
        baseline = height > 0 ? measure.defaultBaselineOffset(for: font) + height - own - raise : font.ascender
        let p = NSMutableParagraphStyle()
        p.tabStops = []
        p.defaultTabInterval = stops
        if tv.textLayoutManager != nil {        // TextKit 1 asks for the height of each line, below
            p.minimumLineHeight = height
            p.maximumLineHeight = height
        }
        style = p
        tv.defaultParagraphStyle = p            // the empty line at the end has no paragraph that could be asked for
        tv.typingAttributes[.paragraphStyle] = p
        guard let storage = tv.textStorage else { return }
        let all = NSRange(location: 0, length: storage.length)
        if tv.textLayoutManager == nil { storage.addAttribute(.paragraphStyle, value: p, range: all) }
        layOutAgain(all)
    }

    /// How far in the rows of a wrapped line may start.
    private func widest() -> CGFloat {
        guard tv.textLayoutManager != nil, let container = tv.textContainer, container.widthTracksTextView else { return 0 }
        return max(0, (container.size.width - 2 * container.lineFragmentPadding) * CGFloat(Settings.number("wrapIndent")) / 100)
    }
    func widthChanged() {
        let most = widest(), far = CGFloat(farthest) * space
        guard most != limit else { return }
        let same = min(far, most) == min(far, limit)
        limit = most
        if same { return }
        hanging = [:]
        layOutAgain(NSRange(location: 0, length: tv.textStorage?.length ?? 0))
    }
    /// The look of a line by the white space it starts with.
    private func look(of line: NSString) -> NSParagraphStyle {
        var end = 0
        while end < line.length, [32, 9].contains(line.character(at: end)) { end += 1 }
        guard end > 0 else { return style }
        let far = indent.column(line, from: 0, to: end)
        farthest = max(farthest, far)           // also while nothing goes in: the limit may change
        guard limit > 0 else { return style }
        if let known = hanging[far] { return known }
        let p = style.mutableCopy() as! NSMutableParagraphStyle
        p.headIndent = min(CGFloat(far) * space, limit)
        hanging[far] = p
        return p
    }

    func layOutAgain(_ range: NSRange) {
        if let content = tv.textContentStorage, let storage = tv.textStorage {
            content.performEditingTransaction { storage.edited(.editedAttributes, range: range, changeInLength: 0) }
        } else { tv.layoutManager?.invalidateLayout(forCharacterRange: range, actualCharacterRange: nil) }
        tv.needsDisplay = true
    }

    // MARK: TextKit 2

    func textContentStorage(_ content: NSTextContentStorage, textParagraphWith range: NSRange) -> NSTextParagraph? {
        guard let text = content.textStorage?.attributedSubstring(from: range) else { return nil }
        let shown = NSMutableAttributedString(attributedString: text)
        // also where nothing is set: AppKit writes the style that is typed with into a text it loads, and that one may be an older one
        shown.addAttribute(.paragraphStyle, value: look(of: shown.mutableString), range: NSRange(location: 0, length: shown.length))
        return NSTextParagraph(attributedString: shown)
    }

    private final class Paragraph: NSTextLayoutFragment {
        var above: CGFloat = 0, below: CGFloat = 0, raise: CGFloat = 0
        override var topMargin: CGFloat { above }
        override var bottomMargin: CGFloat { below }
        override func draw(at point: CGPoint, in context: CGContext) { super.draw(at: CGPoint(x: point.x, y: point.y - raise), in: context) }
        override var renderingSurfaceBounds: CGRect { let r = super.renderingSurfaceBounds; return r.union(r.offsetBy(dx: 0, dy: -raise)) }
    }

    func textLayoutManager(_ layout: NSTextLayoutManager, textLayoutFragmentFor location: NSTextLocation, in element: NSTextElement) -> NSTextLayoutFragment {
        let fragment = Paragraph(textElement: element, range: element.elementRange)
        fragment.raise = raise
        if let room { (fragment.above, fragment.below) = room(layout.offset(from: layout.documentRange.location, to: location)) }
        return fragment
    }

    // MARK: TextKit 1

    /// TextKit 1 does not ask about the empty line at the end.
    final class Layout: NSLayoutManager {
        override func setExtraLineFragmentRect(_ rect: NSRect, usedRect: NSRect, textContainer: NSTextContainer) {
            var rect = rect, used = usedRect
            if let look = delegate as? LineLook, look.height > 0 { rect.size.height = look.height; used.size.height = look.height }
            super.setExtraLineFragmentRect(rect, usedRect: used, textContainer: textContainer)
        }
    }

    func layoutManager(_ layout: NSLayoutManager, shouldSetLineFragmentRect rect: UnsafeMutablePointer<NSRect>, lineFragmentUsedRect used: UnsafeMutablePointer<NSRect>,
                       baselineOffset: UnsafeMutablePointer<CGFloat>, in container: NSTextContainer, forGlyphRange glyphs: NSRange) -> Bool {
        if height > 0 {
            rect.pointee.size.height = height
            used.pointee.size.height = height
            baselineOffset.pointee = baseline
        }
        guard let room, let text = tv.textStorage?.mutableString else { return height > 0 }
        let line = layout.characterRange(forGlyphRange: glyphs, actualGlyphRange: nil), paragraph = text.paragraphRange(for: NSRange(location: line.location, length: 0))
        let (above, below) = room(paragraph.location)
        if line.location == paragraph.location, above > 0 { rect.pointee.size.height += above; used.pointee.origin.y += above; baselineOffset.pointee += above }
        if NSMaxRange(line) == NSMaxRange(paragraph), below > 0 { rect.pointee.size.height += below }
        return height > 0 || above > 0 || below > 0
    }
}
