import Cocoa

/// What stands beside each other in an editor window: the text, and the result when it is shown. The system's split view, so dividers, full screen and
/// the look of the sidebar are the system's. A pane keeps its width when the window is resized; the text takes the rest.
final class EditorSplit: NSSplitViewController {
    private let text: NSSplitViewItem
    private(set) var result: NSSplitViewItem?

    /// `size` is what the text has now: a window takes the size of the view controller it is given.
    init(text view: NSView, size: NSSize) {
        text = NSSplitViewItem(viewController: Self.host(view))
        super.init(nibName: nil, bundle: nil)
        splitView.isVertical = true
        splitView.dividerStyle = .thin
        addSplitViewItem(text)
        self.view.setFrameSize(size)
        applySettings()
    }

    required init?(coder: NSCoder) { fatalError("not used") }

    private static func host(_ view: NSView) -> NSViewController {
        let c = NSViewController()
        c.view = view
        return c
    }

    /// The least widths are settings.
    func applySettings() {
        text.minimumThickness = CGFloat(max(0, Settings.number("studioMinEditorWidth")))
        result?.minimumThickness = CGFloat(max(0, Settings.number("studioMinPaneWidth")))
    }

    func showResult(_ view: NSView, width: CGFloat) {
        guard result == nil else { return }
        let item = NSSplitViewItem(viewController: Self.host(view))
        item.holdingPriority = text.holdingPriority + 1
        result = item
        applySettings()
        addSplitViewItem(item)
        self.view.layoutSubtreeIfNeeded()
        splitView.setPosition(max(text.minimumThickness, splitView.bounds.width - width - splitView.dividerThickness), ofDividerAt: splitViewItems.count - 2)
    }

    func hideResult() {
        result.map(removeSplitViewItem)
        result = nil
    }
}

/// The bar of an editor window: the file's name with its folder or the state of the build under it (the window's title and subtitle), Build, and the
/// button that shows the result. Build says what it will make when the pointer rests on it; while it runs it is Stop. Its menu has the rest of what makes files.
final class EditorBar: NSObject, NSToolbarDelegate, NSMenuDelegate {
    weak var owner: EditorWindowController?
    private static let build = NSToolbarItem.Identifier("build"), result = NSToolbarItem.Identifier("result")
    private(set) var buildItem: NSMenuToolbarItem?
    private(set) var resultItem: NSToolbarItemGroup?

    /// Before the window gets its remembered frame: a bar added afterwards makes the window higher every time it opens.
    func install(in window: NSWindow) {
        let bar = NSToolbar(identifier: "pdfmdedit.editor")
        bar.delegate = self
        bar.displayMode = .iconOnly
        bar.allowsUserCustomization = false
        window.toolbarStyle = .unified
        window.toolbar = bar
    }

    func toolbarAllowedItemIdentifiers(_ toolbar: NSToolbar) -> [NSToolbarItem.Identifier] { toolbarDefaultItemIdentifiers(toolbar) }
    func toolbarDefaultItemIdentifiers(_ toolbar: NSToolbar) -> [NSToolbarItem.Identifier] { [.flexibleSpace, Self.build, Self.result] }

    func toolbar(_ toolbar: NSToolbar, itemForItemIdentifier id: NSToolbarItem.Identifier, willBeInsertedIntoToolbar flag: Bool) -> NSToolbarItem? {
        switch id {
        case Self.build:
            let item = NSMenuToolbarItem(itemIdentifier: id)
            item.label = "Build"
            item.target = self
            item.action = #selector(pressBuild(_:))
            item.isBordered = true
            let menu = NSMenu()
            menu.delegate = self
            item.menu = menu
            if #available(macOS 26.0, *) { item.style = .prominent }
            buildItem = item
            refresh()
            return item
        case Self.result:
            let image = NSImage(systemSymbolName: "sidebar.trailing", accessibilityDescription: "Result")!
            let item = NSToolbarItemGroup(itemIdentifier: id, images: [image], selectionMode: .selectAny, labels: ["Result"], target: self, action: #selector(pressResult(_:)))
            item.label = "Result"
            resultItem = item
            refresh()
            return item
        default:
            return nil
        }
    }

    /// The key of a command as the menus show it, in brackets; nothing when it has none.
    private func key(_ id: String) -> String {
        let key = Shortcuts.current().keys[id] ?? ""
        return key.isEmpty ? "" : " (\(Shortcuts.label(key)))"
    }

    /// What the buttons say and which one is pressed in.
    func refresh() {
        let running = owner?.builder.running == true, shown = owner?.studio.isShown == true
        let name: String = (owner?.document as? NSDocument)?.displayName ?? "this file"
        buildItem?.title = running ? "Stop" : "Build"
        buildItem?.toolTip = running ? "Stop the build" : "Build \(name)" + key("file.build")
        resultItem?.setSelected(shown, at: 0)
        resultItem?.subitems.first?.toolTip = (shown ? "Hide the result" : "Show the result beside the text") + key("view.preview")
    }

    @objc func pressBuild(_ sender: Any?) { owner?.builder.running == true ? owner?.builder.stop() : owner?.buildDocument(sender) }
    @objc func pressResult(_ sender: Any?) { owner?.togglePreview(sender) }

    /// The menu beside Build, made when it opens: the same commands as in the menu bar, so their names and keys are the table's.
    func menuNeedsUpdate(_ menu: NSMenu) {
        menu.removeAllItems()
        for id in ["file.build", "file.buildWhole", "-", "view.log", "file.export"] {
            if id == "-" { menu.addItem(.separator()); continue }
            guard let command = CommandTable.shared.commands[id] else { continue }
            let item = NSMenuItem(title: command.title, action: nil, keyEquivalent: "")
            if id == "file.export" { item.submenu = ExportTable.makeMenu() }
            else if let action = CommandTable.shared.action(id) {
                item.action = Selector(action.selector)
                if let key = Shortcuts.current().keys[id].flatMap(CommandTable.menuKey) { (item.keyEquivalent, item.keyEquivalentModifierMask) = key }
            }
            menu.addItem(item)
        }
    }
}
