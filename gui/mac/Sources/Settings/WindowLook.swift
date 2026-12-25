import Cocoa

/// The frame of a window that holds the text (title bar, tabs, find bar, buttons) goes dark or light with the text's theme: a dark theme in a light appearance
/// was a black text in a white window. The setting `themeWindow` = 0 leaves the frame with the system. Keep the object as long as the window lives.
final class WindowLook {
    private var system: NSKeyValueObservation?
    private var settings: NSObjectProtocol?

    /// `changed` runs after each change of the system's appearance or of the settings, when the window has its new look.
    init(_ window: NSWindow, changed: @escaping () -> Void) {
        let apply = { [weak window] in
            if let window { WindowLook.paint(window) }
            changed()
        }
        system = NSApplication.shared.observe(\.effectiveAppearance) { _, _ in apply() }
        settings = NotificationCenter.default.addObserver(forName: Settings.changed, object: nil, queue: .main) { _ in apply() }
        WindowLook.paint(window)
    }

    private static func paint(_ window: NSWindow) {
        window.appearance = Palette.windowAppearance
        window.backgroundColor = Palette.windowBackground      // what the glass of the sidebar and of the bar lies on
    }

    deinit { settings.map(NotificationCenter.default.removeObserver) }
}
