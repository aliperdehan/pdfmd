import Cocoa

/// AppKit selections use UTF-16 offsets. A CRLF separator has two offsets but is one editing unit.
final class EditorTextView: NSTextView {
    /// Told which ranges are about to get which text, by typing, Paste, Undo or Replace All alike, and when it is done: what stands at places of the text moves with it.
    weak var follower: TextFollower?
    /// How its lines stand; the layout only knows it weakly.
    var look: LineLook?
    /// What ends a line of its file: Return and pasted lines put in the same, or the file would have two kinds.
    var lineBreak: () -> String = { "\n" }

    /// The Edit menu's Find items, by their tags.
    var finder: ((Int) -> Void)?
    override func performTextFinderAction(_ sender: Any?) {
        if let finder { finder((sender as? NSMenuItem)?.tag ?? 1) } else { super.performTextFinderAction(sender) }
    }
    override func validateUserInterfaceItem(_ item: NSValidatedUserInterfaceItem) -> Bool {
        finder != nil && item.action == #selector(performTextFinderAction(_:)) ? FindBar.tags.contains(item.tag) : super.validateUserInterfaceItem(item)
    }

    /// Return starts the new line as far in as the one it ends. Of a line that holds nothing but that space none is left behind.
    override func insertNewline(_ sender: Any?) {
        guard isEditable, let text = textStorage?.mutableString else { return }
        let r = selectedRange(), start = text.paragraphRange(for: NSRange(location: r.location, length: 0)).location
        var end = start
        while end < r.location, [32, 9].contains(text.character(at: end)) { end += 1 }
        let space = text.substring(with: NSRange(location: start, length: end - start)), from = end == r.location ? start : r.location
        insertText(lineBreak() + space, replacementRange: NSRange(location: from, length: NSMaxRange(r) - from))
    }
    // AppKit would put in U+2028 or U+2029 for these keys, which Markdown does not know as the end of a line
    override func insertLineBreak(_ sender: Any?) { insertNewline(sender) }
    override func insertParagraphSeparator(_ sender: Any?) { insertNewline(sender) }
    override func insertNewlineIgnoringFieldEditor(_ sender: Any?) { insertNewline(sender) }

    /// Control-K at the end of a line takes the line's end. AppKit does nothing there when that is CRLF.
    override func deleteToEndOfParagraph(_ sender: Any?) {
        let r = selectedRange()
        if r.length == 0, let text = textStorage?.mutableString, r.location + 1 < text.length, text.character(at: r.location) == 13, text.character(at: r.location + 1) == 10 { deleteForward(sender) }
        else { super.deleteToEndOfParagraph(sender) }
    }

    /// One edit, as one step for Undo.
    func make(_ e: Insert.Edit) {
        guard let storage = textStorage, storage.mutableString.substring(with: e.range) != e.put, shouldChangeText(in: e.range, replacementString: e.put) else { return }
        storage.replaceCharacters(in: e.range, with: e.put)
        didChangeText()
        setSelectedRange(e.selection)
        scrollRangeToVisible(e.selection)
    }
    /// Several edits (rising), as one step for Undo; false when nothing may be changed now. The text between them is written once, however many they are.
    func make(_ edits: [(range: NSRange, put: String)]) -> Bool {
        guard let storage = textStorage, let first = edits.first, let last = edits.last, isEditable, !hasMarkedText() else { return false }
        breakUndoCoalescing()
        guard shouldChangeText(inRanges: edits.map { NSValue(range: $0.range) }, replacementStrings: edits.map(\.put)) else { return false }
        storage.beginEditing()
        if edits.count < 100 { for e in edits.reversed() { storage.replaceCharacters(in: e.range, with: e.put) } } else {
            let whole = NSUnionRange(first.range, last.range), out = NSMutableString(), text = storage.mutableString
            var at = whole.location
            for e in edits { out.append(text.substring(with: NSRange(location: at, length: e.range.location - at))); out.append(e.put); at = NSMaxRange(e.range) }
            storage.replaceCharacters(in: whole, with: out as String)
        }
        storage.endEditing()
        didChangeText()
        breakUndoCoalescing()
        return true
    }
    /// Tab, Shift+Tab and Backspace, where they know of tabs (`Insert.key`). Its rules read lines by their line feeds, which a file of the old Mac has none of.
    private func press(_ key: String) -> Bool {
        guard isEditable, !hasMarkedText(), lineBreak() != "\r", let text = textStorage?.mutableString,
              let e = Insert.key(key, in: text, selection: selectedRange(), lineEnd: lineBreak(), indent: .chosen) else { return false }
        make(e)
        return true
    }
    override func insertTab(_ sender: Any?) { if !press("Tab") { super.insertTab(sender) } }
    override func insertBacktab(_ sender: Any?) { _ = press("Shift+Tab") }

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

    /// Where input methods, dictation and the emoji picker open their windows. With TextKit 2 AppKit leaves out how far in a wrapped row starts.
    override func firstRect(forCharacterRange range: NSRange, actualRange: NSRangePointer?) -> NSRect {
        var rect = super.firstRect(forCharacterRange: range, actualRange: actualRange)
        guard let layout = textLayoutManager, let window, let from = layout.location(layout.documentRange.location, offsetBy: range.location),
              let to = layout.location(from, offsetBy: range.length), let part = NSTextRange(location: from, end: to) else { return rect }
        layout.enumerateTextSegments(in: part, type: .selection, options: .rangeNotRequired) { _, frame, _, _ in
            rect.origin.x = window.convertToScreen(self.convert(frame.offsetBy(dx: self.textContainerOrigin.x, dy: self.textContainerOrigin.y), to: nil)).minX
            return false
        }
        return rect
    }

    override func setFrameSize(_ size: NSSize) {
        super.setFrameSize(size)
        look?.widthChanged()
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
        if press("Backspace") { return }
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
