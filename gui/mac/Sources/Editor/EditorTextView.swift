import Cocoa

/// AppKit selections use UTF-16 offsets. A CRLF separator has two offsets but is one editing unit.
final class EditorTextView: NSTextView {
    /// Told which ranges are about to get which text, by typing, Paste, Undo or Replace All alike, and when it is done: what stands at places of the text moves with it.
    weak var follower: TextFollower?
    /// How its lines stand; the layout only knows it weakly.
    var look: LineLook?
    /// What ends a line of its file: Return and pasted lines put in the same, or the file would have two kinds.
    var lineBreak: () -> String = { "\n" }

    override func insertNewline(_ sender: Any?) { insertText(lineBreak(), replacementRange: selectedRange()) }
    // AppKit would put in U+2028 or U+2029 for these keys, which Markdown does not know as the end of a line
    override func insertLineBreak(_ sender: Any?) { insertNewline(sender) }
    override func insertParagraphSeparator(_ sender: Any?) { insertNewline(sender) }
    override func insertNewlineIgnoringFieldEditor(_ sender: Any?) { insertNewline(sender) }

    /// Paste, a drop and the Services menu.
    override func readSelection(from board: NSPasteboard, type: NSPasteboard.PasteboardType) -> Bool {
        guard isEditable, type == .string, let text = board.string(forType: .string) else { return super.readSelection(from: board, type: type) }
        let own = text.replacingOccurrences(of: "\r\n", with: "\n").replacingOccurrences(of: "\r", with: "\n").replacingOccurrences(of: "\n", with: lineBreak())
        guard own != text else { return super.readSelection(from: board, type: type) }
        breakUndoCoalescing()
        insertText(own, replacementRange: selectedRange())
        breakUndoCoalescing()
        return true
    }

    override func didChangeText() {
        super.didChangeText()
        follower?.textChanged()
    }

    private func splitsCRLF(at offset: Int) -> Bool {
        guard let text = textStorage?.mutableString, offset > 0, offset < text.length else { return false }
        return text.character(at: offset - 1) == 13 && text.character(at: offset) == 10
    }

    private func wholeLineEndings(in range: NSRange) -> NSRange {
        guard range.location != NSNotFound else { return range }
        if range.length == 0 {
            guard splitsCRLF(at: range.location) else { return range }
            let step = selectedRange().location > range.location ? -1 : 1
            return NSRange(location: range.location + step, length: 0)
        }
        let start = range.location - (splitsCRLF(at: range.location) ? 1 : 0)
        let end = NSMaxRange(range) + (splitsCRLF(at: NSMaxRange(range)) ? 1 : 0)
        return NSRange(location: start, length: end - start)
    }

    override func setSelectedRange(_ range: NSRange) {
        super.setSelectedRange(wholeLineEndings(in: range))
    }

    override func setSelectedRange(_ range: NSRange, affinity: NSSelectionAffinity, stillSelecting: Bool) {
        super.setSelectedRange(wholeLineEndings(in: range), affinity: affinity, stillSelecting: stillSelecting)
    }

    override func setSelectedRanges(_ ranges: [NSValue], affinity: NSSelectionAffinity, stillSelecting: Bool) {
        var adjusted: [NSValue] = []
        for value in ranges {
            let range = wholeLineEndings(in: value.rangeValue)
            if let previous = adjusted.last?.rangeValue, NSMaxRange(previous) >= range.location {
                adjusted[adjusted.count - 1] = NSValue(range: NSUnionRange(previous, range))
            } else {
                adjusted.append(NSValue(range: range))
            }
        }
        super.setSelectedRanges(adjusted, affinity: affinity, stillSelecting: stillSelecting)
    }

    override func insertText(_ string: Any, replacementRange: NSRange) {
        super.insertText(string, replacementRange: wholeLineEndings(in: replacementRange))
    }

    override func deleteBackward(_ sender: Any?) {
        let range = selectedRange()
        if range.length == 0 && splitsCRLF(at: range.location - 1) {
            setSelectedRange(NSRange(location: range.location - 2, length: 2))
        }
        super.deleteBackward(sender)
    }

    override func deleteForward(_ sender: Any?) {
        let range = selectedRange()
        if range.location != NSNotFound && range.length == 0 && splitsCRLF(at: range.location + 1) {
            setSelectedRange(NSRange(location: range.location, length: 2))
        }
        super.deleteForward(sender)
    }

    // Operations with explicit ranges, such as Replace in the Find bar, can bypass the selection.
    override func shouldChangeText(in range: NSRange, replacementString: String?) -> Bool {
        guard replacementString == nil || wholeLineEndings(in: range) == range else { return false }
        guard super.shouldChangeText(in: range, replacementString: replacementString) else { return false }
        if let replacementString { follower?.textWillChange([range], [replacementString]) }
        return true
    }

    override func shouldChangeText(inRanges ranges: [NSValue], replacementStrings: [String]?) -> Bool {
        guard replacementStrings == nil || ranges.allSatisfy({ wholeLineEndings(in: $0.rangeValue) == $0.rangeValue }) else { return false }
        guard super.shouldChangeText(inRanges: ranges, replacementStrings: replacementStrings) else { return false }
        if let replacementStrings { follower?.textWillChange(ranges.map(\.rangeValue), replacementStrings) }
        return true
    }
}

protocol TextFollower: AnyObject {
    func textWillChange(_ ranges: [NSRange], _ strings: [String])
    func textChanged()
}
