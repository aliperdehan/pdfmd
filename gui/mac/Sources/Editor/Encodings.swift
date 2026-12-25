import Cocoa

/// The encoding in the status bar: what its menu offers for a document, and what a choice does.
extension EditorDocument {
    /// The encodings the status bar offers for a file that is not UTF-8 (the setting `encodings`).
    static var readable: [String.Encoding] {
        Settings.string("encodings").split(separator: ",").compactMap {
            let e = CFStringConvertIANACharSetNameToEncoding($0.trimmingCharacters(in: .whitespaces) as CFString)
            return e == kCFStringEncodingInvalidId ? nil : String.Encoding(rawValue: CFStringConvertEncodingToNSStringEncoding(e))
        }
    }
    var encodingName: String { encodingDisplayName(encoding) + (hasUTF8BOM ? " with BOM" : "") + (notUTF8 ? ", read-only" : "") }

    /// What an item of that menu does.
    enum EncodingChoice { case readAs(String.Encoding), utf8(bom: Bool) }
    /// What a click on the encoding in the status bar offers: UTF-8 with or without a BOM, and for a file that is something else how to read it, too.
    func encodingMenu() -> NSMenu {
        let menu = NSMenu()
        func add(_ title: String, _ value: EncodingChoice, _ on: Bool) {
            let item = menu.addItem(withTitle: title, action: #selector(chooseEncoding(_:)), keyEquivalent: "")
            item.target = self; item.representedObject = value; item.state = on ? .on : .off
        }
        if notUTF8 {
            menu.addItem(withTitle: "Read As", action: nil, keyEquivalent: "")
            var offered = Self.readable
            if !offered.contains(encoding) { offered.insert(encoding, at: 0) }
            for e in offered { add(encodingDisplayName(e), .readAs(e), e == encoding) }
            menu.addItem(.separator())
        }
        for bom in [false, true] { add((notUTF8 ? "Convert to " : "") + "UTF-8" + (bom ? " with BOM" : ""), .utf8(bom: bom), !notUTF8 && bom == hasUTF8BOM) }
        return menu
    }
    @objc func chooseEncoding(_ item: NSMenuItem) {
        switch item.representedObject as? EncodingChoice {
        case .utf8(let bom): take(Form(encoding: .utf8, bom: bom, foreign: false))
        case .readAs(let e): read(as: e)
        case nil: break
        }
    }
    /// The window writes the text in another form from now on, in one step for Undo.
    private func take(_ new: Form) {
        let old = form
        guard new != old, controller?.parts.textView.hasMarkedText() != true else { return }
        controller?.parts.textView.breakUndoCoalescing()
        undoManager?.registerUndo(withTarget: self) { $0.take(old) }
        if undoManager?.isUndoing == false, undoManager?.isRedoing == false { undoManager?.setActionName("Change of Encoding") }
        form = new
        controller?.showForm(self)
        compareWithFile()
    }
    /// The bytes of a file that is not UTF-8, read in another encoding. Nothing of the file changes.
    private func read(as new: String.Encoding) {
        guard notUTF8, new != encoding, let foreignBytes else { return }
        guard String(data: foreignBytes, encoding: new) != nil else {
            lastReloadError = NSError(domain: NSCocoaErrorDomain, code: NSFileReadInapplicableStringEncodingError, userInfo: [
                NSLocalizedDescriptionKey: "This file cannot be read as \(encodingDisplayName(new)).", NSLocalizedRecoverySuggestionErrorKey: "Some of its bytes mean nothing in that encoding. Choose another one."])
            if !Self.quietErrors, let lastReloadError { presentError(lastReloadError) }
            return
        }
        chosenEncoding = new
        try? read(from: foreignBytes, ofType: fileType ?? "Markdown and text")
    }
}
