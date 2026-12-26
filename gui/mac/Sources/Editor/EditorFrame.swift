import Cocoa

/// What stands beside each other in an editor window: the sidebar and the result, each when it is shown, and the text between them. The system's split view, so dividers, full screen and
/// the look of the sidebar are the system's. A pane keeps its width when the window is resized; the text takes the rest.
final class EditorSplit: NSSplitViewController {
    private let side: NSSplitViewItem, text: NSSplitViewItem
    private(set) var result: NSSplitViewItem?
    private var sideWatch: NSKeyValueObservation?
    /// The sidebar was shown or hidden: by the button, the menu, or its edge dragged to the window's.
    var sidebarChanged: ((Bool) -> Void)?

    /// `size` is what the text has now: a window takes the size of the view controller it is given.
    init(sidebar: NSViewController, text view: NSView, size: NSSize) {
        side = NSSplitViewItem(sidebarWithViewController: sidebar)
        text = NSSplitViewItem(viewController: Self.host(view))
        super.init(nibName: nil, bundle: nil)
        splitView.isVertical = true
        splitView.dividerStyle = .thin
        side.canCollapse = true
        side.isCollapsed = true
        side.collapseBehavior = .preferResizingSiblingsWithFixedSplitView        // the window stays, the text gives the room
        addSplitViewItem(side)
        addSplitViewItem(text)
        self.view.setFrameSize(size)
        applySettings()
        sideWatch = side.observe(\.isCollapsed) { [weak self] _, _ in
            guard let self, self.told != self.sidebarShown else { return }
            self.told = self.sidebarShown
            self.sidebarChanged?(self.sidebarShown)
        }
    }

    /// Up to the divider. The view itself can be narrower: macOS 26 insets it by 8 points, and with its own width remembered it would shrink at every drag.
    var sidebarWidth: CGFloat { textStart - gap }
    private var textStart: CGFloat { let view = text.viewController.view; return splitView.convert(view.bounds, from: view).minX }
    /// What lies between the place given to the divider and the text. macOS 26 draws none beside a sidebar and still says 1 for its thickness: taken as said, the sidebar lost a point with
    /// every tab that took over its width.
    private lazy var gap = splitView.dividerThickness
    private var told = false
    var sidebarShown: Bool { !side.isCollapsed }

    /// `width`: another tab's, else the remembered one.
    func setSidebar(_ show: Bool, animated: Bool, width: CGFloat? = nil) {
        guard show != sidebarShown || (show && width.map { abs($0 - sidebarWidth) > 0.5 } == true) else { return }
        if animated { side.animator().isCollapsed = !show; return }
        side.isCollapsed = !show
        view.layoutSubtreeIfNeeded()
        guard show else { return }
        let place = max(side.minimumThickness, width ?? CGFloat(Settings.number("sidebarWidth")))
        splitView.setPosition(place, ofDividerAt: 0)
        view.layoutSubtreeIfNeeded()
        if (0...splitView.dividerThickness).contains(textStart - place) { gap = textStart - place }
    }

    override func toggleSidebar(_ sender: Any?) { setSidebar(!sidebarShown, animated: !Settings.checking) }

    override func splitViewDidResizeSubviews(_ notification: Notification) {
        super.splitViewDidResizeSubviews(notification)
        guard let divider = notification.userInfo?["NSSplitViewDividerIndex"] as? Int, NSSplitView.isDragged else { return }
        if divider == 0, sidebarShown, sidebarWidth >= side.minimumThickness { Settings.store.set(Double(Int(sidebarWidth)), forKey: "sidebarWidth") }
        if divider == splitViewItems.count - 2, let result, resultWidth >= result.minimumThickness { Settings.store.set(Double(Int(resultWidth)), forKey: "studioPaneWidth") }
    }

    required init?(coder: NSCoder) { fatalError("not used") }

    private static func host(_ view: NSView) -> NSViewController {
        let c = NSViewController()
        c.view = view
        return c
    }

    /// The least widths are settings.
    func applySettings() {
        side.minimumThickness = CGFloat(max(0, Settings.number("sidebarMinWidth")))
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
        setResultWidth(width)
    }

    var resultWidth: CGFloat { result?.viewController.view.frame.width ?? 0 }

    func setResultWidth(_ width: CGFloat) {
        guard result != nil else { return }
        view.layoutSubtreeIfNeeded()
        splitView.setPosition(max(text.minimumThickness, splitView.bounds.width - width - splitView.dividerThickness), ofDividerAt: splitViewItems.count - 2)
    }

    func hideResult() {
        result.map(removeSplitViewItem)
        result = nil
    }
}

extension NSSplitView {
    /// A divider is being dragged by hand. AppKit tells of a moved divider also when the app moves one or a pane opens, and a width remembered then is not
    /// one that somebody chose.
    static var isDragged: Bool { NSApp.currentEvent?.type == .leftMouseDragged }
}

/// The bar of an editor window: the button that shows the sidebar, the file's name with its folder or the state of the build under it (the window's title and subtitle), Build, and the
/// button that shows the result. Build says what it will make when the pointer rests on it; while it runs it is Stop. Its menu has the rest of what makes files.
final class EditorBar: NSObject, NSToolbarDelegate, NSMenuDelegate {
    weak var owner: EditorWindowController?
    private static let build = NSToolbarItem.Identifier("build"), result = NSToolbarItem.Identifier("result"), side = NSToolbarItem.Identifier("sidebar"), insert = NSToolbarItem.Identifier("insert")
    private(set) var sideItem: NSToolbarItem?
    private(set) var insertItem: NSMenuToolbarItem?
    private(set) var buildItem: NSMenuToolbarItem?
    private(set) var resultItem: NSToolbarItem?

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
    func toolbarDefaultItemIdentifiers(_ toolbar: NSToolbar) -> [NSToolbarItem.Identifier] { [Self.side, .flexibleSpace, Self.insert, Self.build, Self.result] }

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
        case Self.insert:
            let item = NSMenuToolbarItem(itemIdentifier: id)
            item.label = "Insert"
            item.toolTip = "Insert"
            item.image = NSImage(systemSymbolName: "plus", accessibilityDescription: "Insert")
            item.isBordered = true
            item.showsIndicator = false
            let menu = NSMenu()
            menu.delegate = self
            item.menu = menu
            insertItem = item
            return item
        case Self.side:
            let item = pane(id, "sidebar.leading", #selector(pressSidebar(_:)))
            item.isNavigational = true          // left of the name
            sideItem = item
            refresh()
            return item
        case Self.result:
            let item = pane(id, "sidebar.trailing", #selector(pressResult(_:)))
            resultItem = item
            refresh()
            return item
        default:
            return nil
        }
    }

    /// The button of a pane. It looks the same whether the pane is shown or not, as in the system's apps: the pane says that itself, and Build stays the only button in colour.
    /// What a press does is in its label (`refresh`), for VoiceOver and the menu of a narrow window.
    private func pane(_ id: NSToolbarItem.Identifier, _ symbol: String, _ action: Selector) -> NSToolbarItem {
        let item = NSToolbarItem(itemIdentifier: id)
        item.image = NSImage(systemSymbolName: symbol, accessibilityDescription: nil)
        item.isBordered = true
        item.target = self
        item.action = action
        return item
    }

    /// The key of a command as the menus show it, in brackets; nothing when it has none.
    private func key(_ id: String) -> String {
        let key = Shortcuts.current().keys[id] ?? ""
        return key.isEmpty ? "" : " (\(Shortcuts.label(key)))"
    }

    /// What the buttons say.
    func refresh() {
        let running = owner?.builder.running == true, shown = owner?.studio.isShown == true, side = owner?.split?.sidebarShown == true
        let name: String = (owner?.document as? NSDocument)?.displayName ?? "this file"
        buildItem?.title = running ? "Stop" : "Build"
        owner?.studio.sayNoPDF()
        buildItem?.toolTip = running ? "Stop the build" : "Build \(name)" + key("file.build")
        sideItem?.label = side ? "Hide Sidebar" : "Show Sidebar"
        sideItem?.toolTip = (side ? "Hide the files and the outline" : "Show the files and the outline") + key("view.sidePanel")
        resultItem?.label = shown ? "Hide Result" : "Show Result"
        resultItem?.toolTip = (shown ? "Hide the result" : "Show the result beside the text") + key("view.preview")
    }

    @objc func pressBuild(_ sender: Any?) { owner?.builder.running == true ? owner?.builder.stop() : owner?.buildDocument(sender) }
    @objc func pressSidebar(_ sender: Any?) { owner?.toggleSidePanel(sender) }
    @objc func pressResult(_ sender: Any?) { owner?.togglePreview(sender) }

    /// The menus of Build and Insert, made when they open: the same commands as in the menu bar, so their names and keys are the table's.
    func menuNeedsUpdate(_ menu: NSMenu) {
        menu.removeAllItems()
        let inserts = CommandTable.shared.menus.first { $0.title == "Insert" }?.items ?? []
        for id in menu === insertItem?.menu ? inserts : ["file.build", "file.buildWhole", "-", "view.log", "file.export"] {
            if id == "-" { menu.addItem(.separator()); continue }
            guard let command = CommandTable.shared.commands[id] else { continue }
            let item = NSMenuItem(title: command.title, action: nil, keyEquivalent: "")
            item.identifier = NSUserInterfaceItemIdentifier(id)
            if id == "file.export" { item.submenu = ExportTable.makeMenu() }
            else if let action = CommandTable.shared.action(id) {
                item.action = Selector(action.selector)
                if let key = Shortcuts.current().keys[id].flatMap(CommandTable.menuKey) { (item.keyEquivalent, item.keyEquivalentModifierMask) = key }
            }
            menu.addItem(item)
        }
    }
}
