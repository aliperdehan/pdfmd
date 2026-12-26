import Cocoa
import UniformTypeIdentifiers
import WebKit

/// The web studio window: the page of `gui/web` (the project UI that will also run in a browser, served by `pdfmd --serve`) in a WKWebView,
/// with the Mac around it. The native side owns the menu bar and every shortcut, so command R reads the files again instead of reloading the page, command T
/// makes a tab of the project and command S saves by the page's logic: each menu action of this window is sent to the page as a command
/// (`window.appCommand(name)`), and the page tells the window its state (title, unsaved dot) through the message handler `colophon`.
/// With a folder the page runs on the real project: the app starts `pdfmd --serve FOLDER` (`StudioServer`) and loads the page from it. Without a
/// folder it runs on fixtures (a demo project, and what the self-tests use).
final class WebStudioController: NSWindowController, WKScriptMessageHandler, WKNavigationDelegate, WKUIDelegate, NSWindowDelegate, NSMenuItemValidation {
    static var all: [WebStudioController] = []
    /// Set by the smoke test only: private WebKit switches that keep the timers of a hidden page running at their pace.
    static var unthrottled = false

    /// The folder with `index.html`: the app's `Resources/web`; when running from a build folder (`--web-root PATH`, or the source tree next
    /// to `Package.swift`) the checkout's `gui/web`.
    static func webRoot() -> URL? {
        let args = CommandLine.arguments
        if let i = args.firstIndex(of: "--web-root"), i + 1 < args.count { return URL(fileURLWithPath: (args[i + 1] as NSString).expandingTildeInPath) }
        if let r = Bundle.main.resourceURL?.appendingPathComponent("web").absoluteURL, FileManager.default.fileExists(atPath: r.appendingPathComponent("index.html").path) { return r }
        var dir = URL(fileURLWithPath: CommandLine.arguments[0]).resolvingSymlinksInPath().deletingLastPathComponent()
        for _ in 0..<6 {
            for sub in ["gui/web/index.html", "web/index.html"] {
                let c = dir.appendingPathComponent(sub)
                if FileManager.default.fileExists(atPath: c.path) { return c.deletingLastPathComponent() }
            }
            dir = dir.deletingLastPathComponent()
        }
        return nil
    }

    private(set) var web: WKWebView
    var loaded = false
    /// What the page last told: the project, the file, the number of tabs and whether anything is unsaved.
    var state: [String: Any] = [:]
    /// Every message the page posted (the smoke test reads them).
    var messages: [[String: Any]] = []
    /// What the page said through the window's own dialogs (the smoke test answers them without a sheet).
    var dialogAnswer: Bool?

    /// The project folder whose `pdfmd --serve` this window shows; nil for the demo.
    var folder: URL?
    var server: StudioServer?
    /// Why the server did not start (shown in the window; the smoke test reads it).
    var failure: String?
    /// The URL the page was loaded from, once the server has answered.
    var pageURL: URL?
    private(set) var closed = false
    private(set) var ready = false
    var restarting = false
    /// The text has no place yet, and how it gets one (Unsaved.swift).
    var unsaved = false
    var placing = false
    var moving: Move?
    var savedAt: URL?
    var failedPlace: String?
    /// The answer to the panel that asks where a text belongs, for the checks.
    var placeAnswer: ((String) -> URL?)?
    private var recentRestarts: [TimeInterval] = []
    private var restoringTabs = false
    private var replacement: (web: WKWebView, url: URL)?
    private var pendingReady: [(Bool) -> Void] = []
    private var startupDeadline: DispatchWorkItem?
    private(set) var serveCommand: String?
    private var settingsWatch: NSObjectProtocol?
    private var look: WindowLook?

    /// The file the page is on (its current tab), if the window has a folder.
    var currentFileURL: URL? {
        guard let folder, let cur = state["cur"] as? String, !cur.isEmpty else { return nil }
        return folder.appendingPathComponent(cur)
    }

    /// The shortcuts that differ from the table's, for the page's tooltips and its own keys (JSON: command -> key, "none" for none).
    private static func ownKeys() -> String {
        let keys = Shortcuts.current().keys.filter { id, key in Shortcuts.rows.first { $0.id == id }?.key != key }.mapValues { $0.isEmpty ? Shortcuts.none : $0 }
        return (try? JSONSerialization.data(withJSONObject: keys, options: [.sortedKeys])).flatMap { String(data: $0, encoding: .utf8) } ?? "{}"
    }

    /// What the page keeps between windows: its settings, its layout, whether its side panel is open (`studioPage`: name -> JSON). A window's own browser store
    /// begins empty, and belongs to an address whose port is another one each time.
    enum Kept {
        static let key = "studioPage", longest = 10_000
        static var values: [String: String] { Settings.store.dictionary(forKey: key) as? [String: String] ?? [:] }
        /// For the page's start: `{name: value, …}`.
        static var script: String { "{" + values.sorted { $0.key < $1.key }.map { "\(JSONEncoder.quoted($0.key)): \($0.value)" }.joined(separator: ", ") + "}" }

        /// A change that the page tells of; `value` is JSON, nil = back to the default. False: not one of the names, or no JSON.
        @discardableResult static func put(_ name: String, _ value: String?) -> Bool {
            guard name.range(of: "^(set\\.[A-Za-z.]{1,60}|layout|side)$", options: .regularExpression) != nil else { return false }
            if let value, value.utf8.count > longest || (try? JSONSerialization.jsonObject(with: Data(value.utf8), options: .fragmentsAllowed)) == nil { return false }
            var now = values
            guard now[name] != value else { return true }
            now[name] = value
            Settings.store.set(now, forKey: key)
            return true
        }
    }

    private static func makeWeb(project: Bool) -> WKWebView {
        let config = WKWebViewConfiguration()
        if project || Settings.checking { config.websiteDataStore = .nonPersistent() }
        if WebStudioController.unthrottled {   // the smoke test's window is never on screen: WebKit would wake its timers once a second
            for key in ["_setHiddenPageDOMTimerThrottlingEnabled:", "_setPageVisibilityBasedProcessSuppressionEnabled:"] {
                let off = key.contains("Throttling") ? "hiddenPageDOMTimerThrottlingEnabled" : "pageVisibilityBasedProcessSuppressionEnabled"
                if config.preferences.responds(to: NSSelectorFromString(key)) { config.preferences.setValue(false, forKey: off) }
            }
        }
        // the page's own row of menus is not needed: the menu bar has them (`pageCommand`)
        giveScript(to: config.userContentController)
        return WKWebView(frame: .zero, configuration: config)
    }

    /// What the page finds at its start. Given anew when a kept value changes: a page that loads again (Reload, or WebKit after a crash) starts from the newest.
    private static func giveScript(to controller: WKUserContentController) {
        controller.removeAllUserScripts()
        controller.addUserScript(WKUserScript(source: "window.__colophonMenuBar = true; window.__colophonFrame = \(room); window.__colophonKeys = \(ownKeys()); window.__colophonColours = \(Palette.forPage()); window.__colophonKept = \(Kept.script)", injectionTime: .atDocumentStart, forMainFrameOnly: true))
    }

    convenience init(hash: String = "", folder: URL? = nil, file: String? = nil, serveCommand: String? = nil, unsaved: Bool = false) {
        let web = Self.makeWeb(project: folder != nil || unsaved)
        self.init(web: web)
        attach(to: web)
        if folder != nil || unsaved {
            self.folder = folder
            self.unsaved = unsaved
            let name = unsaved ? "a new text" : folder?.lastPathComponent ?? ""
            web.loadHTMLString("<body style='font:15px -apple-system;padding:4em 2em 2em;color:gray'>Starting <code>pdfmd --serve</code> for \(Self.escaped(name))…</body>", baseURL: nil)
            self.serveCommand = serveCommand
            startServer(firstFile: file)
        } else if let root = WebStudioController.webRoot() {
            var url = root.appendingPathComponent("index.html").absoluteURL
            if !hash.isEmpty, let u = URL(string: url.absoluteString + "#" + hash) { url = u }
            web.loadFileURL(url, allowingReadAccessTo: root)
        } else {
            web.loadHTMLString("<body style='font:15px -apple-system;padding:4em 2em 2em'><h2>The web studio's page was not found</h2><p>Expected <code>Resources/web/index.html</code> in the app (or run with <code>--web-root PATH</code>).</p>", baseURL: nil)
        }
    }

    private init(web: WKWebView) {
        self.web = web
        let window = NSWindow(contentRect: NSRect(x: 0, y: 0, width: 1320, height: 840), styleMask: [.titled, .closable, .miniaturizable, .resizable, .fullSizeContentView], backing: .buffered, defer: true)
        window.title = "Colophon Web Studio"        // for the Window menu and VoiceOver; the page's bar stands in its place
        window.titlebarAppearsTransparent = true
        window.titleVisibility = .hidden
        Self.showBar(in: window)
        Self.room = Self.room(in: window)
        Self.giveScript(to: web.configuration.userContentController)
        window.tabbingMode = .disallowed        // its tabs are the project's, inside the page; the system's tab bar is for documents
        window.isReleasedWhenClosed = false
        window.contentView = web
        window.center()
        if !Settings.checking { window.setFrameAutosaveName("WebStudio") }
        super.init(window: window)
        window.delegate = self
        WebStudioController.all.append(self)
        // the page goes by the system's appearance, as the text's colours do, whatever the frame around it has
        let page: () -> Void = { [weak web] in web?.appearance = Palette.windowAppearance == nil ? nil : NSApplication.shared.effectiveAppearance }
        look = WindowLook(window, changed: page)
        page()
        settingsWatch = NotificationCenter.default.addObserver(forName: Settings.changed, object: nil, queue: .main) { [weak self] _ in
            self?.web.evaluateJavaScript("window.appKeys && (window.appKeys(\(Self.ownKeys())), window.appColours(\(Palette.forPage())), 0)", completionHandler: nil)
        }
    }

    required init?(coder: NSCoder) { fatalError() }

    private func attach(to page: WKWebView) {
        page.configuration.userContentController.add(WeakHandler(self), name: "colophon")
        page.navigationDelegate = self
        page.uiDelegate = self
    }

    /// The room of the window's buttons in the page's bar, as `appFrame` takes it.
    private static var room = "null"

    /// An empty toolbar makes the title bar as high as the page's bar and puts the window's buttons in its middle. In a full screen macOS would lay it over the page's bar, so it goes.
    private static func showBar(in window: NSWindow) {
        let bar = NSToolbar(identifier: "pdfmdedit.studio")
        bar.allowsUserCustomization = false
        window.toolbar = bar
        window.toolbarStyle = .unifiedCompact
        window.titlebarSeparatorStyle = .none
    }

    private static func room(in window: NSWindow) -> String {
        let buttons = [NSWindow.ButtonType.closeButton, .miniaturizeButton, .zoomButton].compactMap { window.standardWindowButton($0) }.map { $0.convert($0.bounds, to: nil) }
        guard let first = buttons.map(\.minX).min(), let last = buttons.map(\.maxX).max() else { return "null" }
        let height = window.frame.height - window.contentLayoutRect.height, wide = window.frame.width
        return first < wide / 2 ? "{left: \(last + first), height: \(height)}" : "{right: \(wide - first + wide - last), height: \(height)}"       // a system read from right to left has them on the right
    }

    func windowWillEnterFullScreen(_ notification: Notification) { window?.toolbar = nil; tellRoom("null") }
    func windowDidFailToEnterFullScreen(_ window: NSWindow) { Self.showBar(in: window); tellRoom(Self.room) }
    func windowWillExitFullScreen(_ notification: Notification) { window.map(Self.showBar); tellRoom(Self.room) }
    private func tellRoom(_ room: String) { web.evaluateJavaScript("window.appFrame && (window.appFrame(\(room)), 0)", completionHandler: nil) }

    /// The title bar shows no words, so the page says them too.
    private func say(_ message: String, stays: Bool = false) {
        window?.subtitle = message
        if !message.isEmpty { web.evaluateJavaScript("window.appSay && (window.appSay(\(JSONEncoder.quoted(message)), \(stays)), 0)", completionHandler: nil) }
    }

    @discardableResult
    static func open(hash: String = "") -> WebStudioController {
        let c = WebStudioController(hash: hash)
        c.showWindow(nil)
        c.window?.makeKeyAndOrderFront(nil)
        return c
    }

    /// The studio of a project folder: the window that already shows it (brought forward, and on `file` when one is given), else a new one.
    @discardableResult
    static func open(folder: URL, file: String? = nil, serveCommand: String? = nil, done: ((Bool) -> Void)? = nil) -> WebStudioController {
        let same = folder.standardizedFileURL
        if let c = all.first(where: { $0.folder?.standardizedFileURL == same }) {
            c.showWindow(nil); c.window?.makeKeyAndOrderFront(nil)
            if let file { c.openInPage(file, done: done) } else if let done { c.whenReady(done) }
            return c
        }
        let c = WebStudioController(folder: folder, file: file, serveCommand: serveCommand)
        c.showWindow(nil)
        c.window?.makeKeyAndOrderFront(nil)
        Settings.store.set(folder.path, forKey: "studioLastFolder")
        if let file { c.openInPage(file, done: done) } else if let done { c.whenReady(done) }
        return c
    }

    private static func escaped(_ s: String) -> String {
        s.replacingOccurrences(of: "&", with: "&amp;").replacingOccurrences(of: "<", with: "&lt;").replacingOccurrences(of: ">", with: "&gt;")
    }

    func startServer(firstFile: String? = nil) {
        guard folder != nil || unsaved else { return }
        let s = StudioServer(folder: folder)
        server = s
        let wait = Settings.number("studioServerTimeout")
        startupDeadline?.cancel()
        if wait > 0 {
            let deadline = DispatchWorkItem { [weak self, weak s] in
                guard let self, let s, self.server === s, !self.ready else { return }
                self.serverFailed("The studio page did not become ready within \(Int(wait)) s.")
            }
            startupDeadline = deadline
            DispatchQueue.main.asyncAfter(deadline: .now() + wait, execute: deadline)
        }
        s.start(commandOverride: serveCommand, exited: { [weak self, weak s] status in
            guard let self, let s, self.server === s, !self.closed else { return }
            if self.restarting {
                self.serverFailed("The restarted studio server stopped (status \(status)).")
            } else {
                self.ready = false
                self.restarting = true
                let now = ProcessInfo.processInfo.systemUptime
                let window = Settings.number("studioRestartWindowSeconds")
                self.recentRestarts.removeAll { now - $0 >= window }
                let maximum = Int(Settings.number("studioRestartLimit"))
                guard self.recentRestarts.count < maximum else {
                    self.serverFailed("The studio server stopped (status \(status)). The restart limit was reached (Settings > Studio).")
                    return
                }
                self.recentRestarts.append(now)
                self.say("The studio server stopped (status \(status)). Restarting…")
                self.startServer()
            }
        }) { [weak self, weak s] result in
            guard let self, let s, self.server === s, !self.closed else { return }
            switch result {
            case .success(let url):
                if self.unsaved, let own = s.folder { self.folder = own; Self.remember(own) }
                if self.restarting {
                    let page = Self.makeWeb(project: true)
                    self.attach(to: page)
                    self.replacement = (page, url)
                    page.load(URLRequest(url: url))
                } else {
                    self.pageURL = url
                    self.loaded = false
                    var address = URLComponents(url: url, resolvingAgainstBaseURL: false)
                    if let firstFile {
                        let items = address?.queryItems ?? []
                        address?.queryItems = items + [URLQueryItem(name: "open", value: firstFile)]
                    }
                    self.web.load(URLRequest(url: address?.url ?? url))
                }
            case .failure(let f):
                self.serverFailed(f.message)
            }
        }
    }

    /// The studio of the folder that is set now takes over from the page that is shown, as after a restart.
    func startAgain() {
        restarting = true
        ready = false
        startServer()
    }

    private func serverFailed(_ message: String) {
        var message = message
        if let moving {             // the text is where it was saved to, only its window did not come up again
            moving.server?.stop(); self.moving = nil; restarting = false
            message += "\n\nThe text is saved: \(savedAt?.path ?? "")"
        }
        startupDeadline?.cancel()
        server?.stop()
        server = nil
        failure = message
        if let page = replacement?.web {
            page.stopLoading()
            page.configuration.userContentController.removeScriptMessageHandler(forName: "colophon")
            replacement = nil
        }
        if restoringTabs { web.evaluateJavaScript("window.appResume?.()", completionHandler: nil); restoringTabs = false }
        if restarting {
            say(message, stays: true)
        } else {
            web.loadHTMLString("<body style='font:15px -apple-system;padding:4em 2em 2em'><h2>The studio could not start</h2><pre style='white-space:pre-wrap'>\(Self.escaped(message))</pre>", baseURL: nil)
        }
        finishWaiting(false)
    }

    private func finishWaiting(_ ok: Bool) {
        let callbacks = pendingReady
        pendingReady.removeAll()
        callbacks.forEach { $0(ok) }
    }

    func whenReady(_ done: @escaping (Bool) -> Void) {
        if closed || failure != nil { done(false) }
        else if ready { done(true) }
        else { pendingReady.append(done) }
    }

    private func markReady() {
        ready = true
        startupDeadline?.cancel()
        finishWaiting(true)
    }

    /// Hands the text of an unsaved new file to the page as a new unsaved tab; `done(true)` once the page has it.
    func adopt(text: String, done: @escaping (Bool) -> Void) {
        sendToReadyPage("appAdopt", argument: text, done: done)
    }

    private func sendToReadyPage(_ function: String, argument: String, done: @escaping (Bool) -> Void) {
        whenReady { [weak self] ok in
            guard let self, ok, !self.closed else { done(false); return }
            let page = self.web
            let s = self.server
            page.callAsyncJavaScript("return await window.\(function)(value)", arguments: ["value": argument], in: nil, in: .page) { [weak self, weak page] r in
                guard let self, !self.closed, self.web === page, self.server === s else { done(false); return }
                if case .success(let v) = r { done((v as? Bool) == true) } else { done(false) }
            }
        }
    }

    /// The page saves the file it is on; `done(true)` when nothing of it is unsaved afterwards. What the page still holds unsaved (other tabs)
    /// is put in `state` at once, so that closing the window asks about the right thing.
    func saveCurrent(_ done: @escaping (Bool) -> Void) {
        let page = web, s = server
        web.callAsyncJavaScript("return await window.appSave()", arguments: [:], in: nil, in: .page) { [weak self] r in
            guard let self, !self.closed, self.web === page, self.server === s else { return }
            if case .success(let v) = r, let o = v as? [String: Any] {
                self.state["dirty"] = (o["dirty"] as? Bool) ?? true
                done((o["saved"] as? Bool) == true)
            } else { done(false) }
        }
    }

    // MARK: quitting

    /// The answer to the quit question, for the smoke test (no alert).
    enum QuitChoice { case save, discard, cancel }
    var quitAnswer: QuitChoice?

    /// Whether the page has changes that only the person can settle, asked of the page itself, which first saves what its pause in the typing
    /// would save (`appSettle`). What it posted last when the page cannot answer: still starting, served by an older pdfmd, or a save that hangs.
    func askDirty(_ done: @escaping (Bool) -> Void) {
        let told = (state["dirty"] as? Bool) == true
        let page = web
        var open = true
        let once = { (dirty: Bool) in if open { open = false; done(dirty) } }
        DispatchQueue.main.asyncAfter(deadline: .now() + max(1, Settings.number("studioSaveTimeout"))) { once(true) }
        web.callAsyncJavaScript("return window.appSettle ? await window.appSettle() : window.appDirty ? window.appDirty() : null", arguments: [:], in: nil, in: .page) { [weak self] r in
            guard let self, !self.closed else { once(false); return }
            guard self.web === page else { if open { open = false; self.askDirty(done) }; return }
            if case .success(let v) = r, let dirty = v as? Bool { once(dirty) } else { once(told) }
        }
    }

    /// The page saves every tab that has changes; `done(true)` when nothing is unsaved afterwards.
    func saveAll(_ done: @escaping (Bool) -> Void) {
        let page = web, s = server
        web.callAsyncJavaScript("return window.appSaveAll ? await window.appSaveAll() : null", arguments: [:], in: nil, in: .page) { [weak self] r in
            guard let self, !self.closed, self.web === page, self.server === s else { done(false); return }
            if case .success(let v) = r, let o = v as? [String: Any], let dirty = o["dirty"] as? Bool {
                self.state["dirty"] = dirty
                done(!dirty)
            } else { done(false) }
        }
    }

    /// Before the app quits (`AppDelegate.applicationShouldTerminate`; a studio window is no NSDocument, so the document controller's own
    /// review does not see it): each studio window with changes that are not saved asks in turn: Save (every tab of the page), Don't Save,
    /// or Cancel. `done(false)` keeps the app running: Cancel, or a save that did not go through.
    static func reviewBeforeQuit(_ done: @escaping (Bool) -> Void) {
        var queue = all
        func next() {
            guard !queue.isEmpty else { done(true); return }
            let c = queue.removeFirst()
            if c.unsaved { c.settleUnsaved { gone in if gone { next() } else { done(false) } }; return }
            c.askDirty { dirty in
                guard dirty else { next(); return }
                switch c.askQuit() {
                case .discard: next()
                case .cancel: done(false)
                case .save:
                    c.saveAll { saved in
                        if saved { next(); return }
                        if c.quitAnswer == nil {
                            let a = NSAlert()
                            a.messageText = "Some files of “\(c.projectName)” could not be saved."
                            a.informativeText = "Colophon stays open; the studio says why."
                            a.runModal()
                        }
                        done(false)
                    }
                }
            }
        }
        next()
    }

    private var projectName: String { (state["project"] as? String) ?? folder?.lastPathComponent ?? window?.title ?? "the studio" }

    func askQuit() -> QuitChoice {
        if let answer = quitAnswer { return answer }
        showWindow(nil); window?.makeKeyAndOrderFront(nil)
        let a = NSAlert()
        a.messageText = "Do you want to save the changes made in “\(projectName)”?"
        a.informativeText = "Your changes will be lost if you don't save them."
        a.addButton(withTitle: "Save"); a.addButton(withTitle: "Cancel"); a.addButton(withTitle: "Don't Save")
        switch a.runModal() {
        case .alertFirstButtonReturn: return .save
        case .alertThirdButtonReturn: return .discard
        default: return .cancel
        }
    }

    /// Opens a file of the project in a tab of the page that is running.
    func openInPage(_ path: String, done: ((Bool) -> Void)? = nil) {
        sendToReadyPage("appOpen", argument: path, done: done ?? { _ in })
    }

    // MARK: page -> window

    func userContentController(_ ucc: WKUserContentController, didReceive message: WKScriptMessage) {
        guard !closed, message.frameInfo.isMainFrame, let m = message.body as? [String: Any] else { return }
        if let replacement, message.webView === replacement.web {
            if m["type"] as? String == "ready", m["live"] as? Bool == true { restoreTabs(to: replacement.web) }
            return
        }
        guard message.webView === web else { return }
        if m["type"] as? String == "keep" { if let name = m["key"] as? String, Kept.put(name, m["value"] as? String) { Self.giveScript(to: ucc) }; return }
        messages.append(m)
        if m["type"] as? String == "command", m["command"] as? String == "closeWindow" { window?.performClose(nil); return }      // Close Window, and Close Tab on the last tab
        if m["type"] as? String == "bar" {         // an empty place of the page's bar, which is the title bar
            if m["twice"] as? Bool == true {
                switch UserDefaults.standard.string(forKey: "AppleActionOnDoubleClick") ?? "Maximize" { case "None": break; case "Minimize": window?.performMiniaturize(nil); default: window?.performZoom(nil) }
            } else if let event = NSApp.currentEvent, NSEvent.pressedMouseButtons & 1 == 1 { window?.performDrag(with: event) }
            return
        }
        if m["type"] as? String == "place" { askPlace { _ in }; return }        // Save, for a text that has no place yet
        if m["type"] as? String == "print" {          // a web view cannot print a PDF; only a file of the folder is
            guard let folder, let window, let path = m["path"] as? String, let name = Self.projectFile(for: URL(fileURLWithPath: "/" + path), folder: folder, current: nil) else { return }
            PDFPrint.start(folder.appendingPathComponent(name), in: window)
            return
        }
        if m["type"] as? String == "openFile" {
            guard let folder, let path = m["path"] as? String, let name = Self.projectFile(for: URL(fileURLWithPath: "/" + path), folder: folder, current: nil) else { return }
            let file = folder.appendingPathComponent(name).resolvingSymlinksInPath()
            openOutside(file, Self.isDocument(file))
            return
        }
        if m["type"] as? String == "state" {
            updateState(m)
            // Older pages only post state. A loaded file also proves those pages can accept a handoff.
            if !restarting, !ready, (m["cur"] as? String)?.isEmpty == false {
                if folder == nil { markReady() }
                else {
                    let s = server
                    web.callAsyncJavaScript("return await window.api.live()", arguments: [:], in: nil, in: .page) { [weak self] result in
                        guard let self, !self.closed, !self.ready, !self.restarting, self.server === s, self.failure == nil,
                              case .success(let value) = result, value as? Bool == true else { return }
                        self.markReady()
                    }
                }
            }
        } else if m["type"] as? String == "ready", !restarting, folder == nil || m["live"] as? Bool == true {
            markReady()
        }
    }

    private func updateState(_ m: [String: Any]) {
        state = m
        let project = (m["project"] as? String) ?? "", cur = (m["cur"] as? String) ?? ""
        window?.title = cur.isEmpty ? (project.isEmpty ? "Colophon Web Studio" : project) : "\(cur) — \(project)"
        window?.isDocumentEdited = (m["dirty"] as? Bool) ?? false
    }

    private func restoreTabs(to page: WKWebView) {
        guard !restoringTabs else { return }
        restoringTabs = true
        web.callAsyncJavaScript("return window.appCheckpoint?.() ?? null", arguments: [:], in: nil, in: .page) { [weak self, weak page] result in
            guard let self, let page, self.replacement?.web === page, !self.closed else { return }
            guard case .success(let value) = result else {
                self.serverFailed("Could not collect the studio's open tabs for the restart.")
                return
            }
            let checkpoint = value as? [String: Any]
            if checkpoint == nil, (self.state["dirty"] as? Bool) == true {
                self.serverFailed("Could not collect the studio's unsaved tabs for the restart.")
                return
            }
            let move = self.moving
            page.callAsyncJavaScript(move == nil ? "return await window.appRestoreTabs(checkpoint)" : "return await window.appMoved(checkpoint, names)",
                                     arguments: ["checkpoint": checkpoint ?? NSNull() as Any, "names": move?.names ?? [:]], in: nil, in: .page) { [weak self, weak page] result in
                guard let self, let page, let replacement = self.replacement, replacement.web === page, !self.closed else { return }
                guard case .success(let value) = result, let state = value as? [String: Any] else {
                    self.serverFailed("Could not restore the studio's open tabs after the restart.")
                    return
                }
                self.web.configuration.userContentController.removeScriptMessageHandler(forName: "colophon")
                if let move { self.moving = nil; Self.takeAway(self.web, move.folder) { move.server?.stop() } }
                self.web = page
                self.pageURL = replacement.url
                self.replacement = nil
                self.restoringTabs = false
                self.restarting = false
                self.loaded = true
                self.window?.contentView = page
                if self.window?.styleMask.contains(.fullScreen) == true { self.tellRoom("null") }
                self.say(move == nil ? "Studio server restarted" : "")
                self.updateState(state)
                self.markReady()
            }
        }
    }

    func webView(_ webView: WKWebView, didFinish navigation: WKNavigation!) {
        if !closed, webView === web { loaded = true }
    }

    /// Coming back to the window (or to the app): the page looks at the files on disk, which another program may have changed meanwhile.
    func windowDidBecomeKey(_ notification: Notification) { if folder != nil { command("checkDisk") } }

    /// Links to the web open in the browser. The window itself never leaves the page by a link: a link of the live view to a file of the
    /// project (`[notes](notes.md)`, which the page's address turns into `http://127.0.0.1:PORT/notes.md`) opens that file in a tab of the
    /// page, and any other link that is not to the web (the studio's own server, a `file:` address of the demo) does nothing: it would
    /// replace the page, and its unsaved edits, with a 404. Any other way out of the page (a script, a form) asks first while something is
    /// unsaved. An anchor of the page and the frames inside it (the PDF view) are left alone.
    func webView(_ webView: WKWebView, decidePolicyFor action: WKNavigationAction, decisionHandler: @escaping (WKNavigationActionPolicy) -> Void) {
        guard !closed else { decisionHandler(.cancel); return }
        guard let url = action.request.url else { decisionHandler(.allow); return }
        if webView !== web {
            let target = replacement?.web === webView ? replacement?.url : nil
            decisionHandler(url.scheme == target?.scheme && url.host == target?.host && url.port == target?.port ? .allow : .cancel)
            return
        }
        let own = pageURL.map { url.scheme == $0.scheme && url.host == $0.host && url.port == $0.port } ?? false
        if action.navigationType == .linkActivated, ["http", "https", "mailto"].contains(url.scheme ?? ""), !own {
            NSWorkspace.shared.open(url); decisionHandler(.cancel); return
        }
        guard action.targetFrame?.isMainFrame ?? true else { decisionHandler(.allow); return }
        if let here = webView.url, Self.withoutFragment(url) == Self.withoutFragment(here) {
            let fragmentJump = url.fragment != nil && url.fragment != here.fragment && action.request.httpMethod == "GET"
                && (action.navigationType == .linkActivated || action.navigationType == .other)
            decisionHandler(fragmentJump || mayLeavePage() ? .allow : .cancel); return
        }
        if action.navigationType == .linkActivated {
            if own, let folder, let file = Self.projectFile(for: url, folder: folder, current: state["cur"] as? String) { openInPage(file) } else { NSSound.beep() }
            decisionHandler(.cancel); return
        }
        decisionHandler(mayLeavePage() ? .allow : .cancel)
    }

    private static func withoutFragment(_ url: URL) -> String {
        guard var c = URLComponents(url: url, resolvingAgainstBaseURL: false) else { return url.absoluteString }
        c.fragment = nil
        return c.string ?? url.absoluteString
    }

    /// Gives a file to its own app; what could be a program, a script or a disk image is only shown in the Finder. The checks put their own in.
    var openOutside: (URL, _ document: Bool) -> Void = { file, document in
        if document { NSWorkspace.shared.open(file) } else { NSWorkspace.shared.activateFileViewerSelecting([file]) }
    }
    var filesAnswer: [URL]?
    /// The panel starts in the project's folder once; after that the system remembers where the person was.
    private var panelShown = false
    static func isDocument(_ file: URL) -> Bool {
        guard let type = UTType(filenameExtension: file.pathExtension), !type.conforms(to: .executable), !type.conforms(to: .script) else { return false }
        return [UTType.compositeContent, .spreadsheet, .presentation, .audiovisualContent, .image, .font, .epub].contains { type.conforms(to: $0) }
    }

    /// The file of the project a link of the live view points at, as the page names it (relative to `folder`), or nil when there is no
    /// such file inside the folder. A relative link is resolved by WebKit against the page's address, the folder's top, so for a file in
    /// a subfolder (`parts/`) the name is tried beside that file first, then from the top.
    static func projectFile(for url: URL, folder: URL, current: String?) -> String? {
        let name = url.path.hasPrefix("/") ? String(url.path.dropFirst()) : url.path
        guard !name.isEmpty else { return nil }
        var candidates = [name]
        if let current, current.contains("/") { candidates.insert((current as NSString).deletingLastPathComponent + "/" + name, at: 0) }
        let root = folder.standardizedFileURL.resolvingSymlinksInPath().path
        for candidate in candidates {
            let target = folder.appendingPathComponent(candidate).standardizedFileURL.resolvingSymlinksInPath().path
            var isFolder: ObjCBool = false
            guard target.hasPrefix(root + "/"), FileManager.default.fileExists(atPath: target, isDirectory: &isFolder), !isFolder.boolValue else { continue }
            return String(target.dropFirst(root.count + 1))
        }
        return nil
    }

    /// Whether the window may leave the page: yes when nothing is unsaved, else the author is asked (`dialogAnswer` for the smoke test).
    private func mayLeavePage() -> Bool {
        guard (state["dirty"] as? Bool) == true else { return true }
        if let answer = dialogAnswer { return answer }
        let a = NSAlert()
        a.messageText = "This project has changes that are not saved."
        a.informativeText = "Leaving the studio's page discards them."
        a.addButton(withTitle: "Cancel"); a.addButton(withTitle: "Discard Changes")
        return a.runModal() == .alertSecondButtonReturn
    }

    // The page's alert, confirm and prompt (without these WKWebView answers "no" and says nothing).
    func webView(_ webView: WKWebView, runJavaScriptAlertPanelWithMessage message: String, initiatedByFrame frame: WKFrameInfo, completionHandler: @escaping () -> Void) {
        if dialogAnswer == nil { let a = NSAlert(); a.messageText = message; a.runModal() }
        completionHandler()
    }
    /// The page asks for a file (Insert Image, a table's file): the system's panel, on the project's folder first. The checks give their own answer.
    func webView(_ webView: WKWebView, runOpenPanelWith parameters: WKOpenPanelParameters, initiatedByFrame frame: WKFrameInfo, completionHandler: @escaping ([URL]?) -> Void) {
        if let filesAnswer { completionHandler(filesAnswer.isEmpty ? nil : filesAnswer); return }
        guard let window else { completionHandler(nil); return }
        let panel = NSOpenPanel()
        panel.allowsMultipleSelection = parameters.allowsMultipleSelection
        panel.canChooseDirectories = parameters.allowsDirectories
        if !panelShown { panel.directoryURL = folder }
        panelShown = true
        panel.beginSheetModal(for: window) { completionHandler($0 == .OK ? panel.urls : nil) }
    }
    func webView(_ webView: WKWebView, runJavaScriptConfirmPanelWithMessage message: String, initiatedByFrame frame: WKFrameInfo, completionHandler: @escaping (Bool) -> Void) {
        if let answer = dialogAnswer { completionHandler(answer); return }
        let a = NSAlert(); a.messageText = message
        a.addButton(withTitle: "OK"); a.addButton(withTitle: "Cancel")
        completionHandler(a.runModal() == .alertFirstButtonReturn)
    }
    func webView(_ webView: WKWebView, runJavaScriptTextInputPanelWithPrompt prompt: String, defaultText: String?, initiatedByFrame frame: WKFrameInfo, completionHandler: @escaping (String?) -> Void) {
        let a = NSAlert(); a.messageText = prompt
        let field = NSTextField(frame: NSRect(x: 0, y: 0, width: 280, height: 24)); field.stringValue = defaultText ?? ""
        a.accessoryView = field; a.addButton(withTitle: "OK"); a.addButton(withTitle: "Cancel")
        completionHandler(a.runModal() == .alertFirstButtonReturn ? field.stringValue : nil)
    }

    // MARK: window -> page

    /// Runs one of the page's commands (see `COMMANDS` in `js/app.js`).
    func command(_ name: String) {
        guard !closed, !restoringTabs else { return }
        web.evaluateJavaScript("window.appCommand && window.appCommand(\(JSONEncoder.quoted(name)))", completionHandler: nil)
    }

    // The menu bar's actions, found through the responder chain while this window is the key one. The same selectors belong to the document
    // windows; here they are the page's commands.
    @objc func saveDocument(_ sender: Any?) { command("save") }
    @objc func reloadFile(_ sender: Any?) { command("reload") }
    @objc func buildDocument(_ sender: Any?) { command("build") }
    @objc func buildWholeDocument(_ sender: Any?) { command("buildWhole") }
    @objc func newTab(_ sender: Any?) { command("newTab") }
    /// The Edit menu's Find items, by their tags: the page has a find bar of its own.
    private static let finds = [1: "edit.find", 2: "edit.findNext", 3: "edit.findPrevious", 7: "edit.findSelection", 12: "edit.replace"]
    @objc override func performTextFinderAction(_ sender: Any?) { if let id = Self.finds[(sender as? NSMenuItem)?.tag ?? 1] { command(id) } }
    @objc func undo(_ sender: Any?) { command("undo") }
    @objc func redo(_ sender: Any?) { command("redo") }
    @objc func selectNextTab(_ sender: Any?) { command("nextTab") }
    @objc func selectPreviousTab(_ sender: Any?) { command("previousTab") }
    /// Command-1 to command-8 while the studio is the key window: the page's own tabs (the menu item's tag is the number).
    @objc func selectTabNumber(_ sender: NSMenuItem) { command("tab\(sender.tag)") }
    /// Command-9 while the studio is the key window: the page's last tab.
    @objc func selectLastTab(_ sender: Any?) { command("tabLast") }
    @objc func fitPage(_ sender: Any?) { command("tabLast") }   // the View menu's command-9 item: "Zoom to Fit" in a PDF window, "Last Tab" elsewhere
    /// Every command that only the studio has (the Insert and Format menus, the layouts ...): the page does it, by its id in the command table.
    @objc func insertTemplate(_ sender: Any?) { pageCommand(sender) }        // as the editor's window, with the page's own text
    @objc func toggleSidePanel(_ sender: Any?) { pageCommand(sender) }        // the editor's window has it too, with a sidebar of its own
    @objc func goToLine(_ sender: Any?) { pageCommand(sender) }
    @objc func printPDF(_ sender: Any?) { pageCommand(sender) }
    @objc func togglePreview(_ sender: Any?) { pageCommand(sender) }
    @objc func toggleScrollTogether(_ sender: Any?) { pageCommand(sender) }
    @objc func showBuildLog(_ sender: Any?) { pageCommand(sender) }
    @objc func zoomIn(_ sender: Any?) { pageCommand(sender) }
    @objc func zoomOut(_ sender: Any?) { pageCommand(sender) }
    @objc func actualSize(_ sender: Any?) { pageCommand(sender) }
    @objc func pageCommand(_ sender: Any?) { if let id = (sender as? NSMenuItem)?.identifier?.rawValue { command(id) } }

    func validateMenuItem(_ item: NSMenuItem) -> Bool {
        switch item.action {
        case #selector(pageCommand(_:)), #selector(insertTemplate(_:)), #selector(toggleSidePanel(_:)), #selector(togglePreview(_:)), #selector(toggleScrollTogether(_:)): if item.identifier?.rawValue == "view.preview" { item.title = "Show Result" }; item.state = (state["checked"] as? [String] ?? []).contains(item.identifier?.rawValue ?? "") ? .on : .off
        case #selector(saveDocument(_:)): item.title = "Save"
        case #selector(newTab(_:)): item.title = "New Tab"
        case #selector(fitPage(_:)): item.title = "Last Tab"
        case #selector(performTextFinderAction(_:)): return Self.finds[item.tag] != nil
        default: break
        }
        return true
    }

    /// Closing the window with unsaved changes asks first (the page would lose them without a word).
    func windowShouldClose(_ sender: NSWindow) -> Bool {
        if unsaved { settleUnsaved { _ in }; return false }
        guard (state["dirty"] as? Bool) == true else { return true }
        if let answer = dialogAnswer { return answer }
        // the page saves what it can first; the window closes by itself then, or asks
        guard !settling else { return false }
        settling = true
        askDirty { [weak self, weak sender] dirty in
            guard let self, !self.closed else { return }
            self.settling = false
            if dirty {
                let a = NSAlert()
                a.messageText = "This project has changes that are not saved."
                a.informativeText = "Closing the window discards them."
                a.addButton(withTitle: "Cancel"); a.addButton(withTitle: "Discard Changes")
                guard a.runModal() == .alertSecondButtonReturn else { return }
            }
            sender?.close()
        }
        return false
    }
    var settling = false

    func windowWillClose(_ notification: Notification) {
        closed = true
        settingsWatch.map(NotificationCenter.default.removeObserver)
        startupDeadline?.cancel()
        WebStudioController.all.removeAll { $0 === self }
        server?.stop()
        server = nil
        moving?.server?.stop()
        moving = nil
        replacement?.web.stopLoading()
        replacement?.web.configuration.userContentController.removeScriptMessageHandler(forName: "colophon")
        replacement = nil
        finishWaiting(false)
        web.configuration.userContentController.removeScriptMessageHandler(forName: "colophon")
    }
}

/// The message handler holds its target weakly (WKUserContentController keeps its handlers for good, and the window owns the web view).
final class WeakHandler: NSObject, WKScriptMessageHandler {
    weak var target: WKScriptMessageHandler?
    init(_ t: WKScriptMessageHandler) { target = t }
    func userContentController(_ ucc: WKUserContentController, didReceive message: WKScriptMessage) { target?.userContentController(ucc, didReceive: message) }
}

extension JSONEncoder {
    /// A string as a JavaScript literal.
    static func quoted(_ s: String) -> String {
        guard let d = try? JSONSerialization.data(withJSONObject: [s], options: []), let t = String(data: d, encoding: .utf8) else { return "\"\"" }
        return String(t.dropFirst().dropLast())
    }
}
