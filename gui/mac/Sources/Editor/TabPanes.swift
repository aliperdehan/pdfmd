import Cocoa

/// The tabs of a window look like one window. Each is a window of its own to macOS, with its own sidebar and its own result, so a tab that comes to the front takes over what the tab
/// before it showed: the sidebar and the result, both or none, their widths, and where the list of files stands. Asked for only then, so a tab nobody looks at makes no live view.
/// Kept nowhere: it is read from the tab that was in front; only what the last one showed when it was closed is remembered.
final class TabPanes {
    struct Look {
        var sidebar: Bool, sidebarWidth: CGFloat, folder: String?, filesTop: CGFloat
        var result: Bool, resultWidth: CGFloat, grewBy: CGFloat
    }

    private static let groups = NSMapTable<NSWindowTabGroup, TabPanes>.weakToStrongObjects()
    private weak var front: EditorWindowController?
    private var last: Look?

    /// This tab is in front now, or about to be.
    static func shown(_ tab: EditorWindowController) {
        guard let group = tab.window?.tabGroup else { return }
        let panes = groups.object(forKey: group) ?? TabPanes()
        groups.setObject(panes, forKey: group)
        guard panes.front !== tab else { return }
        if let look = panes.front?.shownPanes ?? panes.last { tab.take(look) }
        panes.front = tab
        panes.last = nil
    }

    static func closing(_ tab: EditorWindowController) {
        guard let all = groups.objectEnumerator() else { return }
        for case let panes as TabPanes in all where panes.front === tab {
            panes.last = tab.shownPanes
            panes.front = nil
        }
    }

    /// Puts a new window among the tabs of another, looking like it from the start.
    static func add(_ window: NSWindow, beside host: NSWindow) {
        if let tab = host.windowController as? EditorWindowController { shown(tab) }
        host.addTabbedWindow(window, ordered: .above)
        if let tab = window.windowController as? EditorWindowController { shown(tab) }
    }
}

extension EditorWindowController {
    var shownPanes: TabPanes.Look {
        TabPanes.Look(sidebar: split.sidebarShown, sidebarWidth: split.sidebarWidth, folder: sidebar.folderKey, filesTop: sidebar.filesTop,
                      result: studio.isShown, resultWidth: split.resultWidth, grewBy: studio.grewBy)
    }

    func take(_ look: TabPanes.Look) {
        split.setSidebar(look.sidebar, animated: false, width: look.sidebarWidth)
        studio.take(shown: look.result, width: look.resultWidth, grewBy: look.grewBy)
        guard look.sidebar, look.folder == sidebar.folderKey else { return }
        split.view.layoutSubtreeIfNeeded()
        sidebar.showFiles()             // folders opened or shut in the other tab
        sidebar.filesTop = look.filesTop
    }
}
