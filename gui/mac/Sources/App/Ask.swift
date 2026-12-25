import Cocoa

extension NSWindow {
    /// A question on the window: one field with Go and Cancel. `then` says whether it took the answer; one it did not take is a beep.
    func ask(_ title: String, hint: String, value: String, then: @escaping (String) -> Bool) {
        let alert = NSAlert(), field = NSTextField(frame: NSRect(x: 0, y: 0, width: 120, height: 22))
        alert.messageText = title
        alert.informativeText = hint
        field.stringValue = value
        field.setAccessibilityLabel(title)
        alert.accessoryView = field
        alert.addButton(withTitle: "Go")
        alert.addButton(withTitle: "Cancel")
        alert.window.initialFirstResponder = field
        alert.beginSheetModal(for: self) { if $0 == .alertFirstButtonReturn, !then(field.stringValue) { NSSound.beep() } }
    }
}
