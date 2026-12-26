import Cocoa

/// The menu bar, made from `gui/web/commands.json`: what the commands of all Colophon windows are called, where they stand and which
/// keys they have, written once for every client (as the syntax table is). Here is only what each one does in this app.
/// The menu bar shows the commands of the window in front (`AppDelegate.showCommands`).
struct CommandTable {
    struct Command {
        let title: String
        let key: String?        // "⇧⌘S": the modifiers in the order ⌃⌥⇧⌘, then a character or Tab, Up, Down, Return, Space
        let setting: String?    // the setting that holds the key instead, where it is not `shortcut.<id>` (Shortcuts.swift)
        let insert: Insert.Command?     // what an Insert or Format command puts into the text
        let kinds: [String]?    // the windows that have it: text, pdf, html, studio (and browser, the page outside this app); nil = every one
    }

    struct Menu {
        let title: String
        let items: [String]     // ids, "-" for a line
    }

    let menus: [Menu]
    let commands: [String: Command]

    /// The action of each command (sent to the first window or object that answers it) and its tag. The three that open a list are made in `buildMenus`.
    static let actions: [String: (selector: String, tag: Int)] = [
        "app.about": ("showAbout:", 0),
        "app.settings": ("showPreferences:", 0),
        "app.hide": ("hide:", 0),
        "app.hideOthers": ("hideOtherApplications:", 0),
        "app.showAll": ("unhideAllApplications:", 0),
        "app.quit": ("terminate:", 0),
        "file.new": ("newDocument:", 0),
        "file.newTab": ("newTab:", 0),
        "file.open": ("openDocument:", 0),
        "file.openFolder": ("openStudioFolder:", 0),
        "file.demo": ("openWebStudio:", 0),
        "file.close": ("performClose:", 0),
        "file.save": ("saveDocument:", 0),
        "file.saveAs": ("saveDocumentAs:", 0),
        "file.revert": ("revertDocumentToSaved:", 0),
        "file.print": ("printPDF:", 0),
        "file.build": ("buildDocument:", 0),
        "file.buildWhole": ("buildWholeDocument:", 0),
        "view.sidePanel": ("toggleSidePanel:", 0),
        "edit.undo": ("undo:", 0),
        "edit.redo": ("redo:", 0),
        "edit.cut": ("cut:", 0),
        "edit.copy": ("copy:", 0),
        "edit.paste": ("paste:", 0),
        "edit.selectAll": ("selectAll:", 0),
        "edit.find": ("performTextFinderAction:", 1),
        "edit.findNext": ("performTextFinderAction:", 2),
        "edit.findPrevious": ("performTextFinderAction:", 3),
        "edit.findSelection": ("performTextFinderAction:", 7),
        "edit.replace": ("performTextFinderAction:", 12),
        "edit.jumpToSelection": ("centerSelectionInVisibleArea:", 0),
        "edit.goToLine": ("goToLine:", 0),
        "edit.nextChange": ("nextOutsideChange:", 0),
        "edit.keepChanges": ("keepOutsideChanges:", 0),
        "edit.putBackChanges": ("putBackOutsideChanges:", 0),
        "view.scrollTogether": ("toggleScrollTogether:", 0),
        "view.wrap": ("toggleWrap:", 0),
        "view.lineNumbers": ("toggleLineNumbers:", 0),
        "view.statusBar": ("toggleStatusBar:", 0),
        "view.pdfSidebar": ("toggleThumbnails:", 0),
        "view.pdfPages": ("showPages:", 0),
        "view.pdfContents": ("showContents:", 0),
        "view.resetPdfSidebar": ("resetSidebarWidth:", 0),
        "view.source": ("showSource:", 0),
        "view.reload": ("reloadFile:", 0),
        "view.log": ("showBuildLog:", 0),
        "view.preview": ("togglePreview:", 0),
        "view.previewHTML": ("previewAsHTML:", 0),
        "view.previewPDF": ("previewAsPDF:", 0),
        "view.autoReload": ("toggleAutoReload:", 0),
        "view.zoomIn": ("zoomIn:", 0),
        "view.zoomOut": ("zoomOut:", 0),
        "view.actualSize": ("actualSize:", 0),
        "view.fitPage": ("fitPage:", 0),
        "view.fitWidth": ("fitWidth:", 0),
        "view.goToPage": ("goToPage:", 0),
        "view.nextPage": ("goToNextPage:", 0),
        "view.previousPage": ("goToPreviousPage:", 0),
        "view.back": ("goBack:", 0),
        "view.forward": ("goForward:", 0),
        "window.minimise": ("performMiniaturize:", 0),
        "window.zoom": ("performZoom:", 0),
        "window.tabBar": ("toggleTabBar:", 0),
        "window.allTabs": ("toggleTabOverview:", 0),
        "window.mergeWindows": ("mergeAllWindows:", 0),
        "window.tabToWindow": ("moveTabToNewWindow:", 0),
        "window.nextTab": ("selectNextTab:", 0),
        "window.previousTab": ("selectPreviousTab:", 0),
        "window.switchMode": ("switchMode:", 0),
        "window.equation": ("toggleWindow", 0),
        "window.front": ("arrangeInFront:", 0),
    ]
    static let lists: Set = ["file.recent", "file.export", "window.tabs", "app.services", "view.pdfLayout"]

    init(data: Data) throws {
        guard let root = try JSONSerialization.jsonObject(with: data) as? [String: Any],
              let menuList = root["menus"] as? [[String: Any]], let table = root["commands"] as? [String: [String: Any]] else {
            throw NSError(domain: "CommandTable", code: 1, userInfo: [NSLocalizedDescriptionKey: "not a command table"])
        }
        menus = menuList.map { Menu(title: $0["title"] as? String ?? "", items: $0["items"] as? [String] ?? []) }
        commands = table.compactMapValues { c in (c["title"] as? String).map { Command(title: $0, key: c["mac"] as? String, setting: c["setting"] as? String, insert: Insert.Command(c), kinds: c["in"] as? [String]) } }
    }

    /// What a menu item of this command sends; nil when this app has no such command. What only the studio does, its page does (`pageCommand:`, by the id).
    func action(_ id: String) -> (selector: String, tag: Int)? {
        CommandTable.actions[id] ?? (commands[id]?.insert != nil ? ("insertTemplate:", 0) : commands[id]?.kinds == ["studio"] ? ("pageCommand:", 0) : nil)
    }

    /// The kind of window that is in front, for the menu bar. Without one the menus are the editor's.
    static func kind(of window: NSWindow?) -> String {
        switch window?.windowController {
        case is WebStudioController: return "studio"
        case is PDFWindowController: return "pdf"
        case is HTMLWindowController: return "html"
        default: return "text"
        }
    }

    /// A menu's rows without a line at an end and without two lines in a row, which is what is left where another client's commands stood.
    static func tidy(_ items: [String]) -> [String] {
        var out: [String] = []
        for id in items where id != "-" || (out.last ?? "-") != "-" { out.append(id) }
        if out.last == "-" { out.removeLast() }
        return out
    }

    /// An app without a menu bar cannot even be quit: when the table is missing or broken (a damaged copy of the app), Quit is there and the reason is said.
    static let shared: CommandTable = {
        do {
            guard let root = WebStudioController.webRoot() else { throw NSError(domain: "CommandTable", code: 2, userInfo: [NSLocalizedDescriptionKey: "no web page folder"]) }
            return try CommandTable(data: Data(contentsOf: root.appendingPathComponent("commands.json")))
        } catch {
            FileHandle.standardError.write(Data("pdfmdedit: the command table cannot be read (\(error.localizedDescription)): only Quit is in the menu\n".utf8))
            return try! CommandTable(data: Data(#"{"menus": [{"title": "Colophon", "items": ["app.quit"]}], "commands": {"app.quit": {"title": "Quit Colophon", "mac": "⌘Q"}}}"#.utf8))
        }
    }()

    /// A key as a menu item has it; nil when the text is not one.
    static func menuKey(_ text: String) -> (key: String, mask: NSEvent.ModifierFlags)? {
        let symbols: [Character: NSEvent.ModifierFlags] = ["⌃": .control, "⌥": .option, "⇧": .shift, "⌘": .command]
        let named = ["Tab": "\t", "Return": "\r", "Space": " ", "Up": String(UnicodeScalar(NSUpArrowFunctionKey)!), "Down": String(UnicodeScalar(NSDownArrowFunctionKey)!)]
            .merging((1...12).map { ("F\($0)", String(UnicodeScalar(NSF1FunctionKey + $0 - 1)!)) }) { a, _ in a }
        var mask: NSEvent.ModifierFlags = []
        var rest = Substring(text)
        while let first = rest.first, let m = symbols[first] { mask.insert(m); rest.removeFirst() }
        guard let key = named[String(rest)] ?? (rest.count == 1 ? rest.lowercased() : nil) else { return nil }
        return (key, mask)
    }
}
