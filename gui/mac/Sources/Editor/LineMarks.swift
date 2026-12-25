import Cocoa

/// A light ground behind some ranges of the text: the lines that belong to the block under the pointer in the live view. As the syntax colours it never touches the text itself, so
/// it is neither an edit nor in the undo stack. The colour is the system's for a find, thinned, so it goes with a light and a dark theme.
final class LineMarks {
    private weak var view: NSTextView?
    private(set) var ranges: [NSRange] = []

    init(_ view: NSTextView) { self.view = view }

    func show(_ new: [NSRange]) {
        guard let view, new != ranges else { return }
        let length = (view.textStorage?.length ?? 0)
        for r in ranges { paint(nil, NSIntersectionRange(r, NSRange(location: 0, length: length)), view) }
        ranges = new.filter { NSMaxRange($0) <= length && $0.length > 0 }
        let ground = NSColor.findHighlightColor.withAlphaComponent(CGFloat(Settings.number("mirrorOpacity") / 100))
        for r in ranges { paint(ground, r, view) }
        view.drawParagraphsAgain()
    }

    private func paint(_ color: NSColor?, _ r: NSRange, _ view: NSTextView) {
        guard r.length > 0 else { return }
        if let layout = view.textLayoutManager {
            guard let content = layout.textContentManager, let from = content.location(content.documentRange.location, offsetBy: r.location),
                  let to = content.location(from, offsetBy: r.length), let range = NSTextRange(location: from, end: to) else { return }
            if let color { layout.addRenderingAttribute(.backgroundColor, value: color, for: range) } else { layout.removeRenderingAttribute(.backgroundColor, for: range) }
        } else if let color { view.layoutManager?.addTemporaryAttribute(.backgroundColor, value: color, forCharacterRange: r)
        } else { view.layoutManager?.removeTemporaryAttribute(.backgroundColor, forCharacterRange: r) }
    }
}

extension NSTextView {
    /// TextKit 2 draws every paragraph in a view of its own, and one that was drawn before its colours came can keep the old picture on the screen (seen after a paste and after an
    /// undo; a picture taken of the view shows nothing of it, that draws everything afresh). Only the paragraphs near the visible ones have a view.
    func drawParagraphsAgain() {
        guard textLayoutManager != nil else { return }
        func again(_ view: NSView) { for v in view.subviews { v.needsDisplay = true; again(v) } }
        again(self)
    }
}
