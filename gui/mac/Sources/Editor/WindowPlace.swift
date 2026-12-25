import Cocoa

extension NSWindow {
    /// The frame that the last window of this kind had, else the middle of the screen, and from now on this window's is remembered. Only one window at a time can hold the name, and AppKit
    /// gives the remembered frame to that one alone: the others are given it here.
    func takePlace(named name: String) {
        if Settings.checking { return }
        if !setFrameUsingName(name) { center() }
        setFrameAutosaveName(name)
    }

    /// A window that would open exactly over another one of the app steps aside, down and to the right by the height of a title bar, and starts again at the top or the left where the
    /// screen ends. The controllers have
    /// `shouldCascadeWindows` off: AppKit's own step put a second window made in code exactly over the first. A window that was put among the tabs of another one stays where they are.
    func stepAside(from others: [NSWindow]? = nil, on room: NSRect? = nil) {
        guard (tabbedWindows?.count ?? 1) < 2, let room = room ?? (screen ?? NSScreen.main)?.visibleFrame else { return }
        let taken = (others ?? NSApp.windows.filter { $0.isVisible && !$0.isMiniaturized }).filter { $0 !== self }.map { NSPoint(x: $0.frame.minX, y: $0.frame.maxY) }
        let step = NSWindow.frameRect(forContentRect: .zero, styleMask: .titled).height
        var corner = NSPoint(x: frame.minX, y: frame.maxY)
        for _ in taken {
            guard taken.contains(where: { abs($0.x - corner.x) < 1 && abs($0.y - corner.y) < 1 }) else { break }
            corner = NSPoint(x: corner.x + step, y: corner.y - step)
            if corner.x + frame.width > room.maxX { corner.x = room.minX }
            if corner.y - frame.height < room.minY { corner.y = room.maxY }
        }
        if corner != NSPoint(x: frame.minX, y: frame.maxY) { setFrameTopLeftPoint(corner) }
    }
}
