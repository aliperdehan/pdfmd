import Cocoa

final class AppDelegate: NSObject, NSApplicationDelegate, NSMenuItemValidation {
    var launchedWithFiles = false

    /// The windows of documents (editor, PDF, HTML) that can sit together as tabs of one window. Tabs are never forced: a new document opens
    /// in a window of its own (command N) unless the system's "Prefer tabs" says otherwise; command T makes a new document in a tab.
    static let tabGroup = NSWindow.TabbingIdentifier("io.github.aliperdehan.pdfmdedit.documents")

    /// The window command T adds a tab to: the key window if it is a document's, else the main window, else none.
    func tabHost() -> NSWindow? {
        for w in [NSApp.keyWindow, NSApp.mainWindow] { if let w, w.tabbingIdentifier == AppDelegate.tabGroup { return w } }
        return nil
    }

    @objc func newTab(_ sender: Any?) { _ = AppDelegate.newTab(next: tabHost(), show: true) }

    /// A new empty document as a tab of `host`; without a host, a window as command N makes it. Returns the new window.
    @discardableResult
    static func newTab(next host: NSWindow?, show: Bool) -> NSWindow? {
        guard let host else { NSDocumentController.shared.newDocument(nil); return nil }
        guard let doc = try? NSDocumentController.shared.openUntitledDocumentAndDisplay(false) else { return nil }
        if doc.windowControllers.isEmpty { doc.makeWindowControllers() }
        guard let window = doc.windowControllers.first?.window else { return nil }
        TabPanes.add(window, beside: host)
        if show { window.makeKeyAndOrderFront(nil) }
        return window
    }

    func applicationWillFinishLaunching(_ note: Notification) {
        NSAppleEventManager.shared().setEventHandler(self, andSelector: #selector(handleURL(_:reply:)),
                                                     forEventClass: AEEventClass(kInternetEventClass), andEventID: AEEventID(kAEGetURL))
    }

    func applicationDidFinishLaunching(_ note: Notification) {
        buildMenus()
        followWindows()
        NSApp.servicesProvider = self
        LiveSettings.install(domain: Bundle.main.bundleIdentifier ?? "io.github.aliperdehan.pdfmdedit")
        let paths = CommandLine.arguments.dropFirst().filter { !$0.hasPrefix("-") && FileManager.default.fileExists(atPath: $0) }
        let waiting = CommandLine.arguments.contains("--colophon-wait")
        launchedWithFiles = !paths.isEmpty || waiting
        for p in paths {
            NSDocumentController.shared.openDocument(withContentsOf: URL(fileURLWithPath: p), display: true) { _, _, error in
                if let error { DocController.tell(error) }
            }
        }
        if waiting && paths.isEmpty { NSDocumentController.shared.newDocument(nil) }
        if !launchedWithFiles, NSRunningApplication.runningApplications(withBundleIdentifier: Bundle.main.bundleIdentifier ?? "").count < 2 { WebStudioController.reopenUnsaved(); WebStudioController.reopenArchives() }
        if CommandLine.arguments.contains("--web") { WebStudioController.open() }   // the web studio at launch (a Mac window around gui/web)
        NSApp.activate(ignoringOtherApps: true)
        PopController.shared.settingsChanged()   // the menu-bar icon and the shortcut, when the setting says so
        NotificationCenter.default.addObserver(forName: Settings.changed, object: nil, queue: .main) { [weak self] _ in
            PopController.shared.settingsChanged(); self.map { $0.showCommands(for: $0.shownKind) }      // a shortcut may be another one now
        }
        DispatchQueue.global(qos: .utility).async { _ = PdfmdTool.cachedResolve(); _ = PdfmdTool.pandoc() }   // so that the About box and the preview have their answer
    }

    // A command-line launch with a file (pdfmd's --editor) always quits with its last window: the command that started it waits for
    // that. Otherwise the setting decides: off (the Mac way) keeps the app, and the Dock icon opens a new window.
    func applicationShouldTerminateAfterLastWindowClosed(_ app: NSApplication) -> Bool {
        launchedWithFiles || (Settings.flag("quitAfterLastWindow") && !Settings.flag("popMenuBar"))   // the menu-bar icon keeps the app
    }

    func applicationShouldHandleReopen(_ app: NSApplication, hasVisibleWindows flag: Bool) -> Bool {
        if !flag { NSDocumentController.shared.newDocument(nil) }
        return false
    }
    /// An untitled editor window opens at a plain launch. Not when files were given, and not when Colophon is only there for the menu-bar
    /// icon: started as a login item (the launch event says so), or always when `popNoStartWindow` is on.
    func applicationShouldOpenUntitledFile(_ app: NSApplication) -> Bool {
        guard !launchedWithFiles && CommandLine.arguments.count < 2 else { return false }
        if Settings.flag("popMenuBar") && (Settings.flag("popNoStartWindow") || launchedAsLoginItem()) { return false }
        return true
    }

    /// Whether the launch event that started the app says "a login item" (best effort: it can only be seen at a real login).
    func launchedAsLoginItem() -> Bool {
        guard let event = NSAppleEventManager.shared().currentAppleEvent else { return false }
        return event.paramDescriptor(forKeyword: AEKeyword(keyAEPropData))?.enumCodeValue == OSType(keyAELaunchedAsLogInItem)
    }

    /// The standard About panel with the app's own words: what it is, how early it is, and the pdfmd it works with: one line, and a "more"
    /// link that opens the details (asked of the shell off the main thread, so the panel opens a moment later).
    @objc func showAbout(_ sender: Any?) {
        DispatchQueue.global().async {
            let head = PdfmdTool.aboutHead()
            DispatchQueue.main.async {
                let style = NSMutableParagraphStyle()
                style.alignment = .center
                let credits = NSMutableAttributedString(string: "the pdfmd workbench\n\n", attributes: [
                    .font: NSFont.boldSystemFont(ofSize: 12), .paragraphStyle: style, .foregroundColor: NSColor.labelColor])
                let small: [NSAttributedString.Key: Any] = [.font: NSFont.systemFont(ofSize: 11), .paragraphStyle: style, .foregroundColor: NSColor.secondaryLabelColor]
                let lines = head.split(separator: "\n", maxSplits: 1)
                credits.append(NSAttributedString(string: String(lines[0]) + "  ", attributes: small))
                var link = small
                link[.link] = URL(string: "colophon://pdfmd")!
                link[.foregroundColor] = NSColor.linkColor
                credits.append(NSAttributedString(string: "more…", attributes: link))
                if lines.count > 1 { credits.append(NSAttributedString(string: "\n" + lines[1], attributes: small)) }
                NSApp.orderFrontStandardAboutPanel(options: [
                    .applicationName: "Colophon",
                    .applicationVersion: "\(appVersion) (early alpha)",
                    .version: "",
                    .credits: credits,
                ])
                NSApp.activate(ignoringOtherApps: true)
            }
        }
    }

    private var versionsPanel: NSPanel?

    /// The details behind the About box's "more": which pdfmd is used, why, and every other one found.
    @objc func showPdfmdVersions(_ sender: Any?) {
        DispatchQueue.global().async {
            let text = PdfmdTool.detailLines().joined(separator: "\n")
            DispatchQueue.main.async {
                let panel = self.versionsPanel ?? NSPanel(contentRect: NSRect(x: 0, y: 0, width: 520, height: 200),
                                                         styleMask: [.titled, .closable, .utilityWindow], backing: .buffered, defer: true)
                panel.isReleasedWhenClosed = false
                panel.title = "pdfmd"
                let field = NSTextField(wrappingLabelWithString: text)
                field.isSelectable = true
                field.font = .monospacedSystemFont(ofSize: 11, weight: .regular)
                field.frame = NSRect(x: 16, y: 14, width: 488, height: 0)
                let fit = field.sizeThatFits(NSSize(width: 488, height: 10_000))
                field.frame = NSRect(x: 16, y: 14, width: 488, height: ceil(fit.height))
                panel.setContentSize(NSSize(width: 520, height: ceil(fit.height) + 28))
                panel.contentView = NSView(frame: NSRect(x: 0, y: 0, width: 520, height: ceil(fit.height) + 28))
                panel.contentView?.addSubview(field)
                self.versionsPanel = panel
                panel.center()
                panel.makeKeyAndOrderFront(nil)
            }
        }
    }

    /// `colophon://pdfmd` (the About box's "more").
    @objc func handleURL(_ event: NSAppleEventDescriptor, reply: NSAppleEventDescriptor) {
        guard let text = event.paramDescriptor(forKeyword: AEKeyword(keyDirectObject))?.stringValue, let url = URL(string: text) else { return }
        if url.host == "pdfmd" { showPdfmdVersions(nil) }
    }

    /// Finder Services / Quick Actions: "Convert with Colophon" (`NSServices` in Info.plist).
    @objc func convertWithColophon(_ pboard: NSPasteboard, userData: String?, error: AutoreleasingUnsafeMutablePointer<NSString?>) {
        let urls = ConvertService.fileURLs(from: pboard)
        guard !urls.isEmpty else {
            error.pointee = "No files were passed to Colophon." as NSString
            return
        }
        NSApp.activate(ignoringOtherApps: true)
        ConvertService.open(urls: urls)
    }

    @objc func openWebStudio(_ sender: Any?) { WebStudioController.open() }

    /// Command-1 to command-8: the nth tab of `window`'s tab group (the window's own order, left to right). False when there is no such tab.
    @discardableResult
    static func selectTab(_ n: Int, in window: NSWindow?) -> Bool {
        guard let window, let tabs = window.tabbedWindows, n >= 1, n <= tabs.count else { return false }
        window.tabGroup?.selectedWindow = tabs[n - 1]
        if let tab = tabs[n - 1].windowController as? EditorWindowController { TabPanes.shown(tab) }
        tabs[n - 1].makeKeyAndOrderFront(nil)
        return true
    }

    /// The menu's command-1 to command-8 for the document windows; the web studio window has its own `selectTabNumber` (its tabs are the page's).
    @objc func selectTabNumber(_ sender: NSMenuItem) { AppDelegate.selectTab(sender.tag, in: NSApp.keyWindow) }

    /// The window that was in use last and is not the web studio: a document's (editor, PDF or HTML), the frontmost first.
    static func lastDocumentWindow() -> NSWindow? {
        NSApp.orderedWindows.first { $0.windowController?.document != nil && !($0.windowController is WebStudioController) && ($0.isVisible || $0.tabbingIdentifier == tabGroup) }
    }

    /// The mode switch (its key is the setting `keySwitchMode`): the window is REPLACED, not just another one raised.
    /// Plain text -> studio: the editor's file is saved and opened in the studio of its project (the file's folder, the one above for a file
    /// of `parts/`), and the editor window closes. An unsaved new file has no folder: its text opens in the studio as it is, whose first save
    /// asks where it belongs (Unsaved.swift), and the editor closes once the page has taken the text.
    /// Studio -> plain text: the page saves the file it is on, which opens in an editor window, and the studio window closes.
    /// A PDF or HTML window is not converted: the studio of its folder opens beside it, on that file.
    @objc func switchMode(_ sender: Any?) {
        guard Self.maySwitch(NSApp.keyWindow) else { return }
        if let studio = NSApp.keyWindow?.windowController as? WebStudioController { backToPlain(from: studio); return }
        guard let doc = NSApp.keyWindow?.windowController?.document as? NSDocument else {
            if let folder = rememberedStudioFolder() { WebStudioController.open(folder: folder) } else { WebStudioController.openUnsaved() }
            return
        }
        guard let editor = doc as? EditorDocument else {
            if let url = doc.fileURL { openStudio(near: url) }
            return
        }
        if let url = editor.fileURL {
            if editor.isDocumentEdited {
                editor.save(withDelegate: self, didSave: #selector(savedForStudio(_:didSave:contextInfo:)), contextInfo: nil)
            } else {
                moveSavedToStudio(editor, url: url)
            }
        } else {
            moveUntitledToStudio(editor)
        }
    }

    /// Not an .mdz: its texts lie in a folder that goes when the studio closes.
    static func maySwitch(_ window: NSWindow?) -> Bool { (window?.windowController as? WebStudioController)?.archive == nil }

    @objc func savedForStudio(_ doc: NSDocument, didSave: Bool, contextInfo: UnsafeMutableRawPointer?) {
        guard didSave, let editor = doc as? EditorDocument, let url = editor.fileURL, !editor.isDocumentEdited else { return }
        moveSavedToStudio(editor, url: url)
    }

    private func moveSavedToStudio(_ doc: EditorDocument, url: URL) {
        openStudio(near: url) { ok in
            Self.finishSavedHandover(doc, url: url, opened: ok)
        }
    }

    @discardableResult
    static func finishSavedHandover(_ doc: EditorDocument, url: URL, opened: Bool) -> Bool {
        guard opened, doc.fileURL == url, !doc.isDocumentEdited, !doc.windowControllers.isEmpty else { return false }
        doc.close()
        return true
    }

    /// The text of an unsaved new file goes to a studio of its own; the editor window closes when the page has it.
    private func moveUntitledToStudio(_ doc: EditorDocument) {
        let text = doc.controller?.currentString() ?? doc.text
        WebStudioController.openUnsaved(text: text) { ok in AppDelegate.finishHandover(doc, sent: text, taken: ok) }
    }

    /// The end of that hand-over. The editor window closes only when the studio took the text AND the window still holds that very text:
    /// what was typed while the studio was starting is not in the studio's tab, so such a window stays open, edited, and says so. A window
    /// that was closed meanwhile is left alone. `quiet` (the smoke test) shows no alert. True when the window was closed.
    @discardableResult
    static func finishHandover(_ doc: EditorDocument, sent text: String, taken ok: Bool, quiet: Bool = false) -> Bool {
        guard !doc.windowControllers.isEmpty else { return false }
        let message: String
        if !ok { message = "The studio did not take the text over." }
        else if (doc.controller?.currentString() ?? doc.text) != text { message = "The text was changed while the studio was starting." }
        else { doc.updateChangeCount(.changeCleared); doc.close(); return true }
        if !quiet {
            let a = NSAlert(); a.messageText = message
            a.informativeText = ok ? "The studio has a new tab with the text as it was at the switch; the editor window keeps the newer text, unsaved." : "It stays in the editor window."
            a.runModal()
        }
        return false
    }

    /// A text without a place goes back as it came, unsaved. One with pictures or other files needs a place first, where the plain window opens it.
    static func plainWindow(from studio: WebStudioController) {
        studio.onlyText { text in
            guard let text else {
                studio.askPlace(closing: true) { saved in
                    guard saved, let file = studio.savedAt else { return }
                    NSDocumentController.shared.openDocument(withContentsOf: file, display: true) { _, _, error in if let error { NSApp.presentError(error) } }
                }
                return
            }
            guard let doc = (try? NSDocumentController.shared.openUntitledDocumentAndDisplay(!Settings.checking)) as? EditorDocument else { return }
            if doc.windowControllers.isEmpty { doc.makeWindowControllers() }
            if !text.isEmpty, let view = doc.controller?.parts.textView, view.shouldChangeText(in: NSRange(location: 0, length: 0), replacementString: text) {
                view.textStorage?.replaceCharacters(in: NSRange(location: 0, length: 0), with: text)
                view.didChangeText()
            }
            guard (doc.controller?.currentString() ?? "") == text else { return }          // the studio keeps what did not arrive
            studio.handedBack()
        }
    }

    /// Back from the studio: the page saves its file, the file opens in an editor window, the studio closes (it asks first when another
    /// tab of it has changes that are not saved).
    private func backToPlain(from studio: WebStudioController) {
        if studio.unsaved { AppDelegate.plainWindow(from: studio); return }
        guard let url = studio.currentFileURL, FileManager.default.fileExists(atPath: url.path) else {
            if let w = AppDelegate.lastDocumentWindow() { w.makeKeyAndOrderFront(nil) } else { NSDocumentController.shared.newDocument(nil) }
            studio.window?.performClose(nil)
            return
        }
        studio.saveCurrent { saved in
            guard saved else { let a = NSAlert(); a.messageText = "The file could not be saved."; a.informativeText = "The studio stays open."; a.runModal(); return }
            NSDocumentController.shared.openDocument(withContentsOf: url, display: true) { _, _, error in
                if let error { NSApp.presentError(error); return }
                studio.window?.performClose(nil)
            }
        }
    }

    private func rememberedStudioFolder() -> URL? {
        guard let last = Settings.store.string(forKey: "studioLastFolder"), FileManager.default.fileExists(atPath: last) else { return nil }
        return URL(fileURLWithPath: last)
    }

    /// The studio of the project that `file` belongs to, on that file: a text to edit, a PDF in the page's own viewer (with the marks), a picture.
    func openStudio(near file: URL, done: ((Bool) -> Void)? = nil) {
        let folder = StudioServer.projectFolder(of: file)
        WebStudioController.open(folder: folder, file: StudioServer.path(of: file, in: folder), done: done)
    }

    static let studioFolderHint = "Choose a folder to open as a project."

    /// The folder panel of File > Open Folder in Studio…; nil when it is cancelled.
    func pickStudioFolder() -> URL? {
        let panel = NSOpenPanel()
        panel.canChooseDirectories = true; panel.canChooseFiles = false; panel.allowsMultipleSelection = false
        panel.prompt = "Open"; panel.message = Self.studioFolderHint
        if let last = Settings.store.string(forKey: "studioLastFolder") { panel.directoryURL = URL(fileURLWithPath: last) }
        return panel.runModal() == .OK ? panel.url : nil
    }

    @objc func openStudioFolder(_ sender: Any?) {
        if let url = pickStudioFolder() { WebStudioController.open(folder: url) }
    }

    /// Quitting asks about the studio windows' changes that are not saved, and about places of a document that wait for an answer (what is not saved of the documents was asked about before this).
    func applicationShouldTerminate(_ sender: NSApplication) -> NSApplication.TerminateReply {
        let waiting = NSDocumentController.shared.documents.contains { ($0 as? EditorDocument)?.asksBeforeQuit == true }
        guard waiting || !WebStudioController.all.isEmpty else { return .terminateNow }
        // after this call: an answer that comes at once would be given before AppKit knows that it waits for one
        DispatchQueue.main.async {
            EditorDocument.reviewBeforeQuit { leave in
                guard let leave else { sender.reply(toApplicationShouldTerminate: false); return }
                WebStudioController.reviewBeforeQuit { go in        // at once when there is no studio window
                    if go { leave() }
                    sender.reply(toApplicationShouldTerminate: go)
                }
            }
        }
        return .terminateLater
    }

    func applicationWillTerminate(_ note: Notification) {
        for c in WebStudioController.all { c.server?.stop() }
        FolderServer.stopAll()
    }

    /// Command-9 is ONE menu item (View > Zoom to Fit, action `fitPage:`): AppKit gives a key to the first item that has it, and does nothing
    /// when that one is off, so two items with the key cannot share it. The PDF window answers `fitPage:` first and the item says "Zoom to
    /// Fit"; in every other window nothing does, the application delegate does, and the item says "Last Tab" (the studio window answers it
    /// itself, with its own tabs).
    @objc func fitPage(_ sender: Any?) { selectLastTab(nil) }

    /// The last tab of the key window's tab group (also Window > Select Tab > Last Tab, which has no key of its own).
    @objc func selectLastTab(_ sender: Any?) { AppDelegate.selectTab(NSApp.keyWindow?.tabbedWindows?.count ?? 0, in: NSApp.keyWindow) }

    /// The menu item for the mode switch (its key is the setting `keySwitchMode`).
    weak var switchItem: NSMenuItem?
    /// The items made from the command table, for `showCommands`.
    private var commandItems: [(item: NSMenuItem, command: CommandTable.Command)] = []
    private var plusItem = NSMenuItem()         // Zoom In once more, for ⌘+
    /// The kind of window whose commands the menu bar shows.
    private(set) var shownKind = "text"

    /// The titles of the menu items that carry command-9 (for the self-test).
    func mainMenu9() -> [String] {
        func walk(_ m: NSMenu) -> [String] { m.items.flatMap { ($0.keyEquivalent == "9" && $0.keyEquivalentModifierMask.intersection(.deviceIndependentFlagsMask) == .command ? [$0.title] : []) + ($0.submenu.map(walk) ?? []) } }
        return NSApp.mainMenu.map(walk) ?? []
    }

    func validateMenuItem(_ item: NSMenuItem) -> Bool {
        if item.action == #selector(switchMode(_:)) {
            item.title = NSApp.keyWindow?.windowController is WebStudioController ? "Switch to Plain Text" : "Switch to Studio"
            return Self.maySwitch(NSApp.keyWindow)
        }
        if item.action == #selector(fitPage(_:)) {
            item.title = "Last Tab"
            return (NSApp.keyWindow?.tabbedWindows?.count ?? 0) > 1
        }
        if item.action == #selector(selectLastTab(_:)) { return (NSApp.keyWindow?.tabbedWindows?.count ?? 0) > 1 }
        return true
    }
    @objc func showPreferences(_ sender: Any?) { PreferencesController.shared.show() }

    func buildMenus() {
        let main = NSMenu(), table = CommandTable.shared
        commandItems = []
        NSApp.mainMenu = main
        for one in table.menus {
            let items = CommandTable.tidy(one.items.filter { $0 == "-" || CommandTable.lists.contains($0) || table.action($0) != nil })   // the rest is another client's
            if items.isEmpty { continue }
            let top = NSMenuItem(), menu = NSMenu(title: one.title)
            main.addItem(top)
            top.submenu = menu
            for id in items {
                if id == "-" { menu.addItem(.separator()); continue }
                guard let command = table.commands[id] else { continue }
                if let list = commandList(id, title: command.title) {
                    let item = NSMenuItem(title: command.title, action: nil, keyEquivalent: "")
                    item.identifier = NSUserInterfaceItemIdentifier(id)
                    item.submenu = list
                    menu.addItem(item)
                    commandItems.append((item, command))
                    continue
                }
                guard let action = table.action(id) else { continue }
                let item = NSMenuItem(title: command.title, action: Selector((action.selector)), keyEquivalent: "")
                item.identifier = NSUserInterfaceItemIdentifier(id)
                item.tag = action.tag
                menu.addItem(item)
                commandItems.append((item, command))
                if id == "window.switchMode" { switchItem = item }              // its title follows the key window (validateMenuItem)
                if id == "window.equation" { item.target = PopController.shared }   // opens it, and closes it when it is the open one
            }
            if one.items.contains("view.zoomIn"), let action = table.action("view.zoomIn") {
                plusItem = NSMenuItem(title: "Zoom In", action: Selector((action.selector)), keyEquivalent: "")
                plusItem.identifier = NSUserInterfaceItemIdentifier("view.zoomIn")
                plusItem.isHidden = true
                plusItem.allowsKeyEquivalentWhenHidden = true
                menu.addItem(plusItem)
            }
            if one.items.contains("help.keys") { NSApp.helpMenu = menu }
            if one.items.contains("window.tabs") { NSApp.windowsMenu = menu }
        }
        showCommands(for: CommandTable.kind(of: NSApp.mainWindow))
    }

    /// The menu bar shows the commands of the kind of window that is in front, and only their items have their keys: AppKit gives a key to the first
    /// item that carries it, also when that one is off or hidden, so ⌥⌘T could not be a table in the studio and the side bar of a PDF.
    func showCommands(for kind: String) {
        shownKind = kind
        let keys = Shortcuts.current().keys
        let studio = NSApp.mainWindow?.windowController as? WebStudioController
        let hidden = studio?.hiddenCommands ?? []
        for (item, command) in commandItems {
            let here = (command.kinds?.contains(kind) ?? true) && !hidden.contains(item.identifier?.rawValue ?? "")
            item.isHidden = !here
            (item.keyEquivalent, item.keyEquivalentModifierMask) = (here ? item.identifier.flatMap { keys[$0.rawValue] }.flatMap(CommandTable.menuKey) : nil) ?? ("", [])
        }
        let zoom = commandItems.first { $0.item.identifier == plusItem.identifier }?.item
        plusItem.keyEquivalent = zoom?.keyEquivalent == "=" ? "+" : ""              // on most keyboards Shift is needed for the sign that is on the key
        plusItem.keyEquivalentModifierMask = zoom?.keyEquivalentModifierMask ?? []
        for top in NSApp.mainMenu?.items ?? [] {               // no line at an end or beside another one, no empty menu
            var line: NSMenuItem?, any = false
            for item in top.submenu?.items ?? [] {
                if item.isSeparatorItem { item.isHidden = true; if any, line == nil { line = item } }
                else if !item.isHidden { line?.isHidden = false; line = nil; any = true }
            }
            top.isHidden = !any && top.submenu !== NSApp.helpMenu
        }
    }

    /// The menu bar follows the window in front.
    func followWindows() {
        let center = NotificationCenter.default
        center.addObserver(forName: NSWindow.didBecomeMainNotification, object: nil, queue: .main) { [weak self] note in self?.showCommands(for: CommandTable.kind(of: note.object as? NSWindow)) }
        center.addObserver(forName: NSWindow.didResignMainNotification, object: nil, queue: .main) { [weak self] _ in
            DispatchQueue.main.async { if NSApp.mainWindow == nil { self?.showCommands(for: "text") } }      // the last one is gone
        }
    }

    /// The commands that open a list.
    private func commandList(_ id: String, title: String) -> NSMenu? {
        let menu = NSMenu(title: title)
        switch id {
        case "file.export":
            return ExportTable.makeMenu()
        case "app.services":  // the system fills it, by what is selected
            NSApp.servicesMenu = menu
        case "view.pdfLayout":  // the choices of the setting, in its order and words
            let rows = PagesView.layoutRows()
            if rows.isEmpty { return nil }
            rows.forEach(menu.addItem)
        case "file.recent":   // the system fills it
            menu.addItem(NSMenuItem(title: "Clear Menu", action: Selector(("clearRecentDocuments:")), keyEquivalent: ""))
        case "window.tabs":
            for n in 1...8 {
                let item = NSMenuItem(title: "Tab \(n)", action: Selector(("selectTabNumber:")), keyEquivalent: String(n))
                item.tag = n
                item.keyEquivalentModifierMask = .command
                menu.addItem(item)
            }
            menu.addItem(NSMenuItem(title: "Last Tab", action: Selector(("selectLastTab:")), keyEquivalent: ""))   // its key, command-9, is View > Zoom to Fit's (see fitPage)
        default:
            return nil
        }
        return menu
    }
}
