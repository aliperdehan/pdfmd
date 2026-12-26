import Cocoa
import WebKit

/// `pdfmdedit --smoke-web`: the web studio window (never shown on screen) with the page of `gui/web` in a real WKWebView, which is Safari's
/// engine and so the engine the page has to look right in. Checks that the page starts and tells the window its state, that each native
/// command reaches the page (save, new tab, render, close tab, undo), that the window's title and unsaved dot follow, that the menu's selectors
/// find this window through the responder chain, that closing with unsaved changes asks, that the page's confirm() is answered (it is
/// silently "no" without a delegate), and the page's own 46-check self-test inside WebKit.
enum WebSmoke {
    static func spin(_ s: Double) { RunLoop.current.run(until: Date().addingTimeInterval(s)) }

    static func js(_ c: WebStudioController, _ code: String) -> Any? {
        var value: Any?
        var done = false
        c.web.evaluateJavaScript(code) { r, _ in value = r; done = true }
        _ = PDFSmoke.wait(5) { done }
        return value
    }

    /// `pdfmdedit --web-screenshot PATH [--dark]`: the page as WebKit draws it, written as a PNG without showing anything on screen.
    static func screenshot(_ args: [String]) {
        NSApplication.shared.setActivationPolicy(.accessory)
        guard let i = args.firstIndex(of: "--web-screenshot"), i + 1 < args.count else { exit(2) }
        NSApp.appearance = NSAppearance(named: args.contains("--dark") ? .darkAqua : .aqua)
        WebStudioController.unthrottled = true
        let c = WebStudioController.open()
        _ = PDFSmoke.wait(15) { c.loaded && ((c.state["tabs"] as? Int) ?? 0) > 0 }
        spin(1.5)
        var done = false
        c.web.takeSnapshot(with: nil) { image, _ in
            if let tiff = image?.tiffRepresentation, let png = NSBitmapImageRep(data: tiff)?.representation(using: .png, properties: [:]) {
                try? png.write(to: URL(fileURLWithPath: args[i + 1]))
            }
            done = true
        }
        _ = PDFSmoke.wait(10) { done }
        exit(done ? 0 : 1)
    }

    /// A link of the live view (a studio on the real folder `dir`, on `parts/10-intro.md`): a file of the project opens in a tab and the
    /// page stays with its unsaved edits; a link to nothing, or a script leaving the page, does not replace it.
    static func links(_ live: WebStudioController, _ dir: URL, _ check: (String, Bool, String) -> Void) {
        func click(_ href: String) { _ = js(live, "(() => { const a = document.createElement('a'); a.href = \(JSONEncoder.quoted(href)); document.querySelector('#live').append(a); a.click(); a.remove(); })(); 0") }
        _ = js(live, "window.pauseWas = window.__app.settings.autosaveDelayMs; window.__app.settings.autosaveDelayMs = '0'; 0")          // on a busy Mac the page would save the text before the link is tried
        defer { _ = js(live, "window.__app.settings.autosaveDelayMs = window.pauseWas; 0") }
        _ = js(live, "window.__app.editor.replaceSelection('Unsaved before the link. ', false); 0")
        _ = PDFSmoke.wait(5) { (live.state["dirty"] as? Bool) == true }
        let page = js(live, "location.href") as? String
        click("report.md")
        check("a link to a file of the project opens it in a tab of the page", PDFSmoke.wait(5) { (live.state["cur"] as? String) == "report.md" }, "\(live.state["cur"] ?? "")")
        check("... and the page stays, with its unsaved edits", js(live, "location.href") as? String == page && (live.state["dirty"] as? Bool) == true, (js(live, "location.href") as? String) ?? "nil")
        click("missing.md")
        spin(0.5)
        check("a link to a file that is not there leaves the page alone", js(live, "location.href") as? String == page && live.loaded, (js(live, "location.href") as? String) ?? "nil")
        live.dialogAnswer = false
        _ = js(live, "location.href = '/elsewhere'; 0")
        spin(0.5)
        check("a script leaving the page asks while something is unsaved (and can say no)", js(live, "location.href") as? String == page, (js(live, "location.href") as? String) ?? "nil")
        live.dialogAnswer = nil
        func inside(_ file: String, _ folder: String) -> String { StudioServer.path(of: URL(fileURLWithPath: file), in: URL(fileURLWithPath: folder)) }
        check("a file's path in its folder, also where the folder's path comes twice in it", inside("/a/f/a/f/x.md", "/a/f") == "a/f/x.md" && inside("/a/f/parts/x.md", "/a/f/") == "parts/x.md" && inside("/x.md", "/") == "x.md", inside("/a/f/a/f/x.md", "/a/f"))
        check("a link of a file in parts/ is tried beside it first", WebStudioController.projectFile(for: URL(string: "http://127.0.0.1:1/10-intro.md")!, folder: dir, current: "parts/10-intro.md") == "parts/10-intro.md", "")
        check("... then from the top of the folder", WebStudioController.projectFile(for: URL(string: "http://127.0.0.1:1/report.md")!, folder: dir, current: "parts/10-intro.md") == "report.md", "")
        check("... and nothing outside the folder is a file of the project", WebStudioController.projectFile(for: URL(string: "http://127.0.0.1:1/../../etc/hosts")!, folder: dir, current: nil) == nil, "")
    }

    /// What one sets in the page is there in the next window, although that one's browser store is a new one.
    static func kept(_ check: (String, Bool, String) -> Void) {
        func page() -> WebStudioController { let c = WebStudioController.open(); _ = PDFSmoke.wait(15) { c.loaded && ((c.state["tabs"] as? Int) ?? 0) > 0 }; return c }
        let was = WebStudioController.Kept.values, first = page()
        _ = js(first, "window.api.setSetting('textInset', '9'); window.api.store.set('side', false); window.api.store.set('openDirs', {a: true}); 0")
        check("the window keeps a setting of the page", PDFSmoke.wait(5) { WebStudioController.Kept.values["set.textInset"] == "\"9\"" && WebStudioController.Kept.values["side"] == "false" }, "\(WebStudioController.Kept.values)")
        check("... and nothing that belongs to one folder", WebStudioController.Kept.values["openDirs"] == nil, "")
        first.close()
        let second = page()
        check("... for the next window", js(second, "window.__app.settings.textInset + ' ' + document.body.dataset.side") as? String == "9 off", "\(js(second, "window.__app.settings.textInset + ' ' + document.body.dataset.side") ?? "nil")")
        _ = js(second, "window.api.clearSetting('textInset'); 0")
        check("a setting taken back is forgotten", PDFSmoke.wait(5) { WebStudioController.Kept.values["set.textInset"] == nil }, "")
        _ = js(second, "window.api.setSetting('textInset', '7'); 0"); _ = PDFSmoke.wait(5) { WebStudioController.Kept.values["set.textInset"] == "\"7\"" }
        _ = js(second, "window.beforeReload = 1; location.reload(); 0")
        let again = "window.beforeReload || !window.__app ? '' : window.__app.settings.textInset + ' ' + document.body.dataset.side"
        check("a page that loads again starts from the newest", PDFSmoke.wait(15) { js(second, again) as? String == "7 off" }, "\(js(second, again) ?? "nil")")
        second.close()
        check("other names, and what is no JSON, are refused", !WebStudioController.Kept.put("theme", "1") && !WebStudioController.Kept.put("set.a'b", "1") && !WebStudioController.Kept.put("set.a", "1; alert(1)") && !WebStudioController.Kept.put("set.a", "\"" + String(repeating: "x", count: WebStudioController.Kept.longest) + "\""), "")
        Settings.store.set(was, forKey: WebStudioController.Kept.key)
    }

    static func run() {
        NSApplication.shared.setActivationPolicy(.accessory)
        var failures = 0
        func check(_ name: String, _ ok: Bool, _ detail: String = "") {
            print("\(ok ? "ok  " : "FAIL") \(name) \(detail)")
            if !ok { failures += 1 }
        }
        guard let root = WebStudioController.webRoot() else { print("FAIL no web root"); exit(1) }
        check("the page is found", FileManager.default.fileExists(atPath: root.appendingPathComponent("index.html").path), root.path.replacingOccurrences(of: NSHomeDirectory(), with: "~"))
        WebStudioController.unthrottled = true
        kept(check)
        check("settings are isolated at check entry", Settings.checking && Settings.store !== UserDefaults.standard && !PdfmdTool.persistDiscovery)
        check("the server announcement refuses non-loopback HTTP and other schemes",
              StudioServer.announced(in: #"{"url":"http://example.invalid:8123/"}"#) == nil
              && StudioServer.announced(in: #"{"url":"https://localhost:8123/"}"#) == nil)
        for address in ["127.0.0.1", "[::1]", "localhost"] {
            check("the server announcement accepts \(address)", StudioServer.announced(
                in: "{\"url\":\"http://\(address):8123/\"}") != nil)
        }

        WebStudioController.unthrottled = true
        let c = WebStudioController.open()
        let state = { (c.state["tabs"] as? Int) ?? 0 }
        check("the page loads and reports its state", PDFSmoke.wait(15) { c.loaded && state() > 0 }, "\(c.state)")
        _ = PDFSmoke.wait(5) { (c.state["cur"] as? String) != nil }
        check("the title is the file and the project", c.window?.title.contains(" — ") == true, c.window?.title ?? "")
        check("it opens with one tab, nothing unsaved", state() == 1 && (c.state["dirty"] as? Bool) == false, "\(c.state)")
        check("the page knows it is in the app", js(c, "window.NATIVE !== null && document.documentElement.classList.contains('native')") as? Bool == true)
        check("the browser-tab layout is not offered", js(c, "(document.querySelector('[data-menu=view]').click(), [...document.querySelectorAll('.popover .mi')].every(m => !m.textContent.includes('Browser Tab')) && (window.appCloseMenus(), true))") as? Bool == true)

        // timers: a hidden WKWebView is throttled by WebKit to one wake-up a second, which would make every wait in a test wrong
        var hops = -1.0
        c.web.callAsyncJavaScript("const t0 = performance.now(); for (let i = 0; i < 20; i++) await new Promise(r => setTimeout(r, 0)); return performance.now() - t0;", arguments: [:], in: nil, in: .page) { r in
            if case .success(let v) = r { hops = (v as? Double) ?? -2 }
        }
        _ = PDFSmoke.wait(30) { hops >= 0 }
        print("  20 chained timers took \(Int(hops)) ms; visible=\(c.window?.isVisible ?? false) occluded=\(!(c.window?.occlusionState.contains(.visible) ?? false)) active=\(NSApp.isActive)")

        // the commands
        c.newTab(nil)
        check("new tab: a second tab with an untitled file", PDFSmoke.wait(5) { state() == 2 } && (c.state["cur"] as? String)?.hasPrefix("untitled") == true, "\(c.state)")
        c.newTab(nil)
        check("new tab again: the next free name", PDFSmoke.wait(5) { state() == 3 } && (c.state["cur"] as? String) == "untitled-2.md", "\(c.state["cur"] ?? "")")
        _ = js(c, "window.__app.settings.autosaveDelayMs = '0'; window.__app.editor.replaceSelection('Typed text with **bold**.', false); 0")
        check("an edit shows the unsaved dot in the window", PDFSmoke.wait(5) { c.window?.isDocumentEdited == true }, "\(c.state["dirty"] ?? "")")

        // closing asks (without autosave); the page's confirm() is answered by the window
        c.dialogAnswer = false
        check("closing the window with unsaved changes asks (and can say no)", c.windowShouldClose(c.window!) == false)
        c.dialogAnswer = true
        check("... and can say yes", c.windowShouldClose(c.window!) == true)
        // quitting asks too (the studio is no NSDocument, so the document controller's review does not see it); the page is asked, not
        // the state it posted last
        var quit: Bool?
        c.quitAnswer = .cancel
        WebStudioController.reviewBeforeQuit { quit = $0 }
        check("quitting with unsaved changes asks, and Cancel keeps the app", PDFSmoke.wait(5) { quit != nil } && quit == false, "\(quit.map(String.init) ?? "nil")")
        c.quitAnswer = .discard; quit = nil
        WebStudioController.reviewBeforeQuit { quit = $0 }
        check("... Don't Save lets it quit", PDFSmoke.wait(5) { quit != nil } && quit == true, "\(quit.map(String.init) ?? "nil")")
        var asked: Bool?
        c.state["dirty"] = false   // as if the page's last message were a key press late
        c.askDirty { asked = $0 }
        check("... and the page itself says what is unsaved", PDFSmoke.wait(5) { asked != nil } && asked == true, "\(asked.map(String.init) ?? "nil")")
        c.quitAnswer = nil
        c.dialogAnswer = false
        _ = js(c, "window.appCommand('closeTab'); 0"); spin(0.3)
        check("a tab with changes stays when the page's confirm() is answered no", state() == 3, "\(state()) tabs")
        c.dialogAnswer = true
        _ = js(c, "window.appCommand('closeTab'); 0")
        check("... and closes when it is answered yes", PDFSmoke.wait(5) { state() == 2 }, "\(state()) tabs")
        c.dialogAnswer = nil

        // save by the page's logic
        _ = js(c, "window.appCommand('previousTab'); 0"); spin(0.2)
        _ = js(c, "window.__app.editor.replaceSelection(' more', false); 0")
        check("previous tab moves to the first file", (c.state["cur"] as? String) != nil && PDFSmoke.wait(5) { c.window?.isDocumentEdited == true })
        c.saveDocument(nil)
        check("save: the unsaved dot goes (file and the other tab)", PDFSmoke.wait(5) { c.window?.isDocumentEdited == false } || (c.state["dirty"] as? Bool) == false, "\(c.state["dirty"] ?? "")")
        _ = js(c, "window.__app.settings.autosaveDelayMs = '100'; window.__app.editor.replaceSelection(' typed', false); 0")
        check("a pause in the typing saves by itself", PDFSmoke.wait(5) { c.window?.isDocumentEdited == true } && PDFSmoke.wait(5) { c.window?.isDocumentEdited == false })
        _ = js(c, "window.__app.settings.autosaveDelayMs = '0'; 0")

        // command-1 and command-2 of the menu reach the page's tabs (the window's own selectTabNumber, found before the app's)
        let first = (c.state["cur"] as? String) ?? ""
        let numbered = { (n: Int) -> NSMenuItem in let i = NSMenuItem(title: "Tab \(n)", action: nil, keyEquivalent: String(n)); i.tag = n; return i }
        c.selectTabNumber(numbered(2))
        check("command-2 in the studio picks the second tab", PDFSmoke.wait(5) { (c.state["cur"] as? String).map { $0 != first && $0.hasPrefix("untitled") } == true }, "\(c.state["cur"] ?? "")")
        c.selectTabNumber(numbered(8))
        spin(0.3)
        check("command-8 with two tabs does nothing", (c.state["cur"] as? String)?.hasPrefix("untitled") == true, "\(c.state["cur"] ?? "")")
        c.selectTabNumber(numbered(1))
        check("command-1 in the studio picks the first tab", PDFSmoke.wait(5) { (c.state["cur"] as? String) == first }, "\(c.state["cur"] ?? "")")
        check("the studio answers the tab-number action before the app does", c.responds(to: Selector(("selectTabNumber:"))))

        // Reload: the live view is made again, whatever the render mode
        _ = js(c, "window.api.lastRender = null; window.__app.editor.replaceSelection('\\n\\nA new paragraph.', false); 0")
        c.reloadFile(nil)
        check("Reload: the live view is rendered at once", PDFSmoke.wait(5) { (js(c, "document.querySelector('#live').textContent.includes('A new paragraph') ") as? Bool) == true })

        // one row: the page's bar is the title bar
        if let w = c.window, let frame = w.contentView?.superview {
            w.layoutIfNeeded()
            let box = { (q: String) -> [Double] in js(c, "(() => { const r = document.querySelector('\(q)').getBoundingClientRect(); return [r.left, r.right, r.top, r.bottom]; })()") as? [Double] ?? [0, 0, 0, 0] }
            let bar = box("#topbar"), side = box("#sideBtn"), tab = box("#tabs .on"), close = w.standardWindowButton(.closeButton)!, zoom = w.standardWindowButton(.zoomButton)!
            let last = zoom.convert(zoom.bounds, to: nil), middle = w.frame.height - close.convert(close.bounds, to: nil).midY
            check("the page has the whole window, and no title is drawn", c.web.frame.height == w.frame.height && w.titleVisibility == .hidden && w.titlebarAppearsTransparent, "\(c.web.frame.height) of \(w.frame.height)")
            check("the window's buttons stand in the middle of the page's bar, beside its first button", abs(middle - (bar[2] + bar[3]) / 2) <= 1 && last.maxX + 4 <= side[0] && side[0] < last.maxX + 24, "middle \(middle), bar \(bar), buttons to \(last.maxX), first \(side)")
            let there = frame.hitTest(NSPoint(x: (tab[0] + tab[1]) / 2, y: w.frame.height - (tab[2] + tab[3]) / 2))
            check("a press on a tab reaches the page, not a title bar", there?.isDescendant(of: c.web) == true, String(describing: there))
            c.windowWillEnterFullScreen(Notification(name: NSWindow.willEnterFullScreenNotification))
            check("in a full screen nothing lies over the bar, and the room of the buttons is given back", w.toolbar == nil && PDFSmoke.wait(5) { box("#sideBtn")[0] < 20 }, "\(box("#sideBtn"))")
            c.windowWillExitFullScreen(Notification(name: NSWindow.willExitFullScreenNotification))
            check("... and taken again afterwards", w.toolbar != nil && PDFSmoke.wait(5) { box("#sideBtn")[0] == side[0] }, "\(box("#sideBtn"))")
        } else { check("the studio has a window", false) }

        // the studio's own commands stand in the menu bar and the page does them; its own row of menus is not shown in this window
        check("the page shows no second row of menus", js(c, "document.querySelector('#menus').offsetParent === null") as? Bool == true)
        func item(_ id: String) -> NSMenuItem { let i = NSMenuItem(title: id, action: #selector(WebStudioController.pageCommand(_:)), keyEquivalent: ""); i.identifier = NSUserInterfaceItemIdentifier(id); return i }
        c.pageCommand(item("insert.footnote"))
        check("Insert > Footnote reaches the text", PDFSmoke.wait(5) { (js(c, "window.__app.editor.getText().includes('[^]')") as? Bool) == true })
        let only = item("view.editorOnly"), both = item("view.split"), menu = NSMenu()
        // as macOS does it before the menu opens: it asks the window itself (a call of `validateMenuItem` here passed while AppKit never made one)
        let last = NSMenuItem(title: "Zoom to Fit", action: #selector(WebStudioController.fitPage(_:)), keyEquivalent: "")
        for i in [only, both, last] { i.target = c; menu.addItem(i) }
        c.pageCommand(only)
        check("a layout has its tick in the menu", PDFSmoke.wait(5) { menu.update(); return only.state == .on && both.state == .off }, "\(c.state["checked"] ?? "")")
        c.pageCommand(both)
        check("... and loses it", PDFSmoke.wait(5) { menu.update(); return only.state == .off && both.state == .on }, "\(c.state["checked"] ?? "")")
        check("command-9 is called Last Tab here", last.title == "Last Tab", last.title)
        check("the menu bar is the studio's when its window is in front", CommandTable.kind(of: c.window) == "studio" && CommandTable.kind(of: nil) == "text")
        let table = CommandTable.shared, own = table.commands.keys.filter { id in table.commands[id]!.kinds?.contains("studio") == true && ["pageCommand:", "insertTemplate:", "toggleSidePanel:", "toggleScrollTogether:", "togglePreview:", "showBuildLog:"].contains(table.action(id)?.selector) }.sorted()
        let known = js(c, "JSON.stringify(\(JSONEncoder.quoted(own.joined(separator: " "))).split(' ').filter(id => !window.appHas(id)))") as? String
        check("the page has every one of them", own.count > 20 && known == "[]", known ?? "nil")

        let tip = { js(c, "document.querySelector('#buildBtn').title.split('\\n')[0]") as? String ?? "" }
        let before = tip()
        Settings.set("shortcut.file.build", "⌥⌘J")
        check("another shortcut is in the page's tooltip at once", before.hasSuffix("(⌘↩)") && PDFSmoke.wait(3) { tip().hasSuffix("(⌥⌘J)") }, "\(before) \(tip())")
        Settings.set("shortcut.file.build", nil)
        check("... and the table's again", PDFSmoke.wait(3) { tip() == before }, tip())

        // the colours: the page works them out as this app does, for every theme, and follows a change of the settings
        let compare = """
        (() => { const own = AppColours, look = S => ['light', 'dark'].map(d => own.resolve(window.FIXTURES.syntaxes, window.FIXTURES.themes, k => S[k], d === 'dark'));
          const [light, dark] = look(SETTINGS), mac = GIVEN; return JSON.stringify([light, dark]) === JSON.stringify([mac.light, mac.dark]) ? 'same' : JSON.stringify([light.roles, mac.light.roles, light.text, mac.light.text]); })()
        """
        var differ: [String] = []
        for (name, more) in Theme.available().map({ ($0, [:] as [String: String]) }) + [("Anura", ["category.math": "text", "color.link": "#102030,#A0B0C0", "color.lineNumbers": "#010203,#A1B2C3"]), ("Anura", ["themeCanvas": "0"]), ("Lakritz", ["themeWindow": "0"])] {
            guard Theme.file(named: name)?.path.contains("/web/themes/") == true else { continue }        // not one of the person's own
            let settings = ["theme": name, "themeDark": "Anura (Dark)"].merging(more) { _, b in b }
            for (k, v) in settings { Settings.set(k, v == "0" ? 0 as Any : v) }
            let given = "JSON.parse(JSON.stringify(\(Palette.forPage())).toLowerCase())", json = String(data: try! JSONSerialization.data(withJSONObject: settings), encoding: .utf8)!
            let answer = js(c, compare.replacingOccurrences(of: "SETTINGS", with: json).replacingOccurrences(of: "GIVEN", with: "(g => ({light: order(g.light), dark: order(g.dark)}))(\(given))")
                .replacingOccurrences(of: "(() => {", with: "(() => { const roles = window.FIXTURES.syntaxes.roles.map(r => r.key), order = l => ({roles: Object.fromEntries(roles.map(k => [k, l.roles[k.toLowerCase()]])), text: l.text, background: l.background, numbers: l.numbers, caret: l.caret, selection: l.selection, dark: l.dark});")) as? String
            if answer != "same" { differ.append("\(name) \(more): \(answer?.prefix(300) ?? "nil")") }
            for k in settings.keys { Settings.set(k, nil) }
        }
        check("the page's rule for the colours gives what the Mac's gives", differ.isEmpty, differ.first ?? "")
        let ground = { js(c, "getComputedStyle(document.querySelector('#editor')).backgroundColor") as? String ?? "" }
        let was = ground()
        let system = NSApp.appearance
        NSApp.appearance = NSAppearance(named: .aqua)
        let look = { "\(js(c, "document.documentElement.dataset.look + ' ' + matchMedia('(prefers-color-scheme: dark)').matches") as? String ?? "") \(c.window.map { Palette.isDark($0.effectiveAppearance) } ?? false)" }
        check("page and window frame are light with a light theme", PDFSmoke.wait(3) { look() == "light false false" }, look())
        Settings.set("theme", "Lakritz"); Settings.set("themeDark", "Lakritz")
        check("another theme in the app's Settings is in the studio at once", PDFSmoke.wait(3) { ground() != was }, "\(was) \(ground())")
        check("a dark one makes page and window frame dark, the page still knows the system is light", PDFSmoke.wait(3) { look() == "dark false true" }, look())
        Settings.set("themeWindow", 0)
        check("... unless themeWindow is off", PDFSmoke.wait(3) { look() == "light false false" }, look())
        Settings.set("themeWindow", nil); Settings.set("theme", nil); Settings.set("themeDark", nil)
        NSApp.appearance = NSAppearance(named: .darkAqua)
        check("they follow the system when it goes dark", PDFSmoke.wait(3) { look() == "dark true true" }, look())
        NSApp.appearance = system
        check("... and the first one again", PDFSmoke.wait(3) { ground() == was }, ground())

        // the responder chain from the page up: the menu's actions find the window controller before the application's own
        for sel in ["newTab:", "reloadFile:", "saveDocument:", "buildDocument:", "buildWholeDocument:", "pageCommand:"] {
            var r: NSResponder? = c.web
            while let x = r, !x.responds(to: Selector(sel)) { r = x.nextResponder }
            check("the menu's \(sel) reaches the web window", (r as AnyObject?) === c, "\(String(describing: r))")
        }
        let find = NSMenuItem(title: "Find Next", action: #selector(NSResponder.performTextFinderAction(_:)), keyEquivalent: "g"); find.tag = 2
        check("Find Next is on", c.validateMenuItem(find))
        find.tag = 12; c.performTextFinderAction(find)
        check("Find and Replace… opens the page's bar with both rows", PDFSmoke.wait(3) { js(c, "!document.getElementById('find').hidden && !document.querySelectorAll('#find .row')[1].hidden") as? Bool == true })
        find.tag = 4
        check("... a Find item that the page does not have is off", c.validateMenuItem(find) == false)

        // links to the web go to the browser, not into the window
        check("the page's own files stay in the window", js(c, "location.protocol") as? String == "file:")

        c.window?.close()
        check("the window is released when closed", PDFSmoke.wait(2) { !WebStudioController.all.contains { $0 === c } })

        // the real folder: the app starts `pdfmd --serve` (the pdfmd the login shell finds), the page loads from it and works on the files
        let fm = FileManager.default
        let dir = fm.temporaryDirectory.appendingPathComponent("colophon-smoke-\(getpid())")
        try? fm.createDirectory(at: dir.appendingPathComponent("parts"), withIntermediateDirectories: true)
        try? "# Real project\n\nHello from the disk.\n".write(to: dir.appendingPathComponent("report.md"), atomically: true, encoding: .utf8)
        try? "# Intro part\n\nText of the part.\n".write(to: dir.appendingPathComponent("parts/10-intro.md"), atomically: true, encoding: .utf8)
        defer { try? fm.removeItem(at: dir) }
        let handoverFile = dir.appendingPathComponent("parts/10-intro.md")
        let editor = Smoke.open(handoverFile)
        let editorURL = editor?.fileURL ?? handoverFile
        var opened: Bool?
        let live = WebStudioController.open(folder: dir, file: "parts/10-intro.md", done: { ok in
            opened = ok
            if let editor { AppDelegate.finishSavedHandover(editor, url: editorURL, opened: ok) }
        })
        check("the editor stays open while the studio starts", editor?.windowControllers.isEmpty == false && opened == nil)
        let started = PDFSmoke.wait(Settings.number("studioServerTimeout") + 15) { live.loaded && opened != nil || live.failure != nil }
        check("the studio starts pdfmd --serve for a folder and loads its page", started && live.failure == nil && live.pageURL?.scheme == "http", live.failure ?? live.pageURL?.host ?? "")
        check("it opens on the file that was asked for", (live.state["cur"] as? String) == "parts/10-intro.md", "\(live.state["cur"] ?? "")")
        check("the page's file acknowledgement closes the saved editor", opened == true && editor?.windowControllers.isEmpty == true)
        check("the page is live, on the folder", js(live, "window.__app.project.name") as? String == dir.lastPathComponent && js(live, "location.protocol") as? String == "http:", "\(js(live, "window.__app.project.name") ?? "")")
        check("the editor holds the file's real text", (js(live, "window.__app.editor.getText()") as? String)?.contains("Text of the part.") == true)
        check("the window knows the file it is on", live.currentFileURL?.lastPathComponent == "10-intro.md")
        // the find bar's search runs beside the page (a worker, which a page opened as a file does not have): one without an end is stopped
        let seek = { (words: String) in _ = js(live, "{ const f = document.getElementById('findText'); f.value = \(words); f.dispatchEvent(new Event('input')) } 0") }
        let says = { js(live, "document.getElementById('findSays').textContent") as? String ?? "" }
        _ = js(live, "window.__app.settings.findSeconds = '1'; window.appCommand('edit.find'); document.getElementById('findRegex').click(); 0")
        seek("'t[a-z]+'")
        check("the find bar searches beside the page", PDFSmoke.wait(5) { says() == "1 of 3" }, says())
        seek("'(?:[^#]|.|\\\\s)+§'")
        spin(0.3)
        let early = says()
        // WebKit gives such an expression up by itself, and says that there is no match
        check("a search without an end is stopped, and the page goes on meanwhile", early == "1 of 3" && PDFSmoke.wait(5) { says().hasPrefix("Stopped") || says() == "Not found" }, early + ", " + says())
        seek("'the'")
        check("... and the next one runs", PDFSmoke.wait(5) { says() == "1 of 1" }, says())
        _ = js(live, "document.getElementById('findClose').click(); window.__app.settings.findSeconds = '5'; window.__app.editor.setSelection(0); 0")
        _ = js(live, "window.__app.editor.replaceSelection('Edited in the app. ', false); 0")
        live.saveDocument(nil)
        let wrote = PDFSmoke.wait(8) { (try? String(contentsOf: dir.appendingPathComponent("parts/10-intro.md")))?.contains("Edited in the app.") == true }
        check("save writes the file on the disk, through the core", wrote)
        // a file another program rewrites while the studio is open: the page shows it again when the window is entered
        try? "# Intro part\n\nRewritten by another program.\n".write(to: dir.appendingPathComponent("parts/10-intro.md"), atomically: true, encoding: .utf8)
        live.windowDidBecomeKey(Notification(name: NSWindow.didBecomeKeyNotification))
        check("the page shows a file again that another program rewrote", PDFSmoke.wait(8) { (js(live, "window.__app.editor.getText()") as? String)?.contains("Rewritten by another program.") == true })
        WebSmoke.links(live, dir, check)
        // both write: another program just before the page's own pause is over, and the page's save finds a file it does not know
        let part = dir.appendingPathComponent("parts/10-intro.md"), onDisk = { (try? String(contentsOf: part, encoding: .utf8)) ?? "" }
        try? "# Intro part\n\nOne.\n\nTwo.\n\nThree.\n".write(to: part, atomically: true, encoding: .utf8)
        _ = js(live, "window.__app.settings.autosaveDelayMs = '300'; window.__app.settings.diskCheckMs = '0'; window.appOpen('parts/10-intro.md').then(() => window.appCommand('checkDisk')); 0")
        _ = PDFSmoke.wait(5) { (js(live, "window.__app.editor.getText()") as? String)?.hasSuffix("Three.\n") == true }
        try? "# Intro part\n\nOne.\n\nTwo.\n\nThree, theirs.\n".write(to: part, atomically: true, encoding: .utf8)
        _ = js(live, "const t = window.__app.editor.getText(); window.__app.editor.replaceRange(t.indexOf('One.'), t.indexOf('One.') + 4, 'One, mine.'); 0")
        check("the page saves by itself, with what another program wrote meanwhile", PDFSmoke.wait(8) { onDisk().contains("One, mine.") && onDisk().contains("Three, theirs.") } && js(live, "window.__app.editor.getText()") as? String == onDisk(), onDisk().debugDescription)
        check("... and marks it", js(live, "document.querySelector('#stOutside').textContent") as? String == "1 change from outside")
        // typed before it is written: the page may look at the disk at any moment, and then the line is not there any more
        _ = js(live, "{ window.__app.settings.autosaveDelayMs = '0'; const t = window.__app.editor.getText(); window.__app.editor.replaceRange(t.indexOf('Two.'), t.indexOf('Two.') + 4, 'Two, mine.'); } 0")
        try? onDisk().replacingOccurrences(of: "Two.", with: "Two, theirs.").write(to: part, atomically: true, encoding: .utf8)
        _ = js(live, "window.__app.settings.autosaveDelayMs = '300'; window.dispatchEvent(new Event('blur')); 0")
        check("where both wrote the same line the page waits for a choice, and the window counts as not saved", PDFSmoke.wait(8) { js(live, "document.querySelectorAll('.cm-card.both').length") as? Int == 1 } && { spin(0.8); return onDisk().contains("Two, theirs.") && live.window?.isDocumentEdited == true }(), onDisk().debugDescription)
        _ = js(live, "[...document.querySelectorAll('.cm-card.both button')].find(b => b.textContent === 'Keep Mine').click(); 0")
        check("... until it is made", PDFSmoke.wait(8) { onDisk().contains("Two, mine.") && live.window?.isDocumentEdited == false }, onDisk().debugDescription)
        // the mode switch's hand-over: the text of an unsaved new file arrives as a new unsaved tab, and the page saves it when asked
        var adopted: Bool?
        live.adopt(text: "Text from the plain editor.\n") { adopted = $0 }
        check("the text of an unsaved file is taken over as a new tab", PDFSmoke.wait(8) { adopted != nil } && adopted == true && (live.state["cur"] as? String)?.hasPrefix("untitled") == true, "\(live.state["cur"] ?? "")")
        check("... and it shows as unsaved", PDFSmoke.wait(5) { (live.state["dirty"] as? Bool) == true })
        var saved: Bool?
        live.saveCurrent { saved = $0 }
        _ = PDFSmoke.wait(8) { saved != nil }
        let untitled = (live.state["cur"] as? String).map { dir.appendingPathComponent($0) }
        check("the page saves it when the window leaves (the file is on the disk with the text)", saved == true && untitled.flatMap { try? String(contentsOf: $0) } == "Text from the plain editor.\n", untitled?.lastPathComponent ?? "nil")
        // quitting with Save writes every tab that has changes, then lets the app quit
        _ = js(live, "window.appOpen('report.md').then(() => window.__app.editor.replaceSelection('Saved at the quit. ', false)); 0")
        _ = PDFSmoke.wait(5) { (live.state["dirty"] as? Bool) == true }
        var quitSaved: Bool?
        live.quitAnswer = .save
        WebStudioController.reviewBeforeQuit { quitSaved = $0 }
        _ = PDFSmoke.wait(8) { quitSaved != nil }
        check("quitting with Save writes the changes and lets the app quit", quitSaved == true && (try? String(contentsOf: dir.appendingPathComponent("report.md")))?.contains("Saved at the quit.") == true, "\(quitSaved.map(String.init) ?? "nil")")
        live.quitAnswer = nil
        _ = js(live, "window.__app.settings.autosaveDelayMs = '0'; window.__app.editor.replaceSelection('Kept during restart. ', false); 0")          // else a busy Mac saves it before the server is stopped
        _ = PDFSmoke.wait(5) { (live.state["dirty"] as? Bool) == true }
        let beforeRestart = live.web
        let beforeText = js(live, "window.__app.editor.getText()") as? String
        let beforeTabs = js(live, "window.__app.tabs.join('|')") as? String
        if let pid = live.server?.lastPid { PdfmdBuild.killTree(pid) }
        check("an unexpected server exit restarts while preserving open tabs and unsaved text",
              PDFSmoke.wait(Settings.number("studioServerTimeout") + 15) { live.web !== beforeRestart || live.failure != nil }
                  && live.web !== beforeRestart
                  && ((live.state["dirty"] as? Bool) == true || (try? String(contentsOf: dir.appendingPathComponent("report.md"), encoding: .utf8)) == beforeText)          // the new page saves by itself again
                  && js(live, "window.__app.editor.getText()") as? String == beforeText
                  && js(live, "window.__app.tabs.join('|')") as? String == beforeTabs,
              live.failure ?? "")
        // a file that is no text: its card, and what its button gives to the system
        let opensWas = live.openOutside
        var handed: [String] = []
        live.openOutside = { handed.append($0.lastPathComponent + ($1 ? " opens" : " in the Finder")) }
        for name in ["old.docx", "run.command"] { try? Data([0x50, 0x4b, 3, 4, 0, 0, 0xff, 0xfe]).write(to: dir.appendingPathComponent(name)) }
        for name in ["old.docx", "run.command"] {
            _ = js(live, "void window.appOpen('\(name)')")
            _ = PDFSmoke.wait(10) { js(live, "document.querySelector('.notText b')?.textContent") as? String == name }
            _ = js(live, "document.querySelector('.notText button')?.click()")
        }
        _ = js(live, "window.NATIVE.post({type: 'openFile', path: '../../etc/hosts'})")
        _ = PDFSmoke.wait(5) { handed.count >= 2 }
        check("a Word file opens in its own app, what could be a program is only shown in the Finder, nothing outside the folder", handed == ["old.docx opens", "run.command in the Finder"], "\(handed)")
        for name in ["old.docx", "run.command"] { _ = js(live, "void window.appCloseTab('\(name)')"); _ = PDFSmoke.wait(3) { js(live, "window.__app.tabs.includes('\(name)')") as? Bool == false }; try? FileManager.default.removeItem(at: dir.appendingPathComponent(name)) }
        live.openOutside = opensWas

        // Insert Image: the page asks the window for the file
        let elsewhere = fm.temporaryDirectory.appendingPathComponent("colophon-pick-\(getpid()).png")
        try? Data([0x89, 0x50, 0x4e, 0x47, 1, 2, 3]).write(to: elsewhere)
        defer { try? fm.removeItem(at: elsewhere) }
        _ = js(live, "void window.appOpen('parts/10-intro.md')")
        _ = PDFSmoke.wait(5) { js(live, "window.__app.cur") as? String == "parts/10-intro.md" }
        let written = "window.__app.editor.getText()", textWas = js(live, written) as? String ?? "?"
        live.filesAnswer = []
        _ = js(live, "window.appCommand('insert.image')")
        check("Insert Image, cancelled in the panel: the text stays", PDFSmoke.wait(5) { js(live, "!document.querySelector('#attachFile')") as? Bool == true } && js(live, written) as? String == textWas)
        live.filesAnswer = [elsewhere]
        _ = js(live, "window.appCommand('insert.image')")
        check("... chosen, it is copied beside the document and linked", PDFSmoke.wait(10) { (js(live, written) as? String ?? "").contains("![](images/10-intro-1.png)") } && fm.contentsEqual(atPath: elsewhere.path, andPath: dir.appendingPathComponent("parts/images/10-intro-1.png").path), "\(js(live, "document.querySelector('#toast').textContent") ?? "") \(js(live, "!!document.querySelector('#attachFile')") ?? "") \(js(live, written) ?? "nil")")
        live.filesAnswer = nil
        _ = js(live, "window.__app.editor.setText(\(JSONEncoder.quoted(textWas)), window.__app.cur)")

        let same = WebStudioController.open(folder: dir)
        check("the same folder again brings the same window forward", same === live)
        _ = js(live, "window.__app.settings.autosaveDelayMs = '0'; window.__app.editor.replaceSelection('Not saved. ', false); 0")
        _ = PDFSmoke.wait(5) { (live.state["dirty"] as? Bool) == true }
        let restartedPage = live.web
        let replacementPid = live.server?.lastPid
        if let replacementPid { PdfmdBuild.killTree(replacementPid) }
        check("the restart budget refuses a second restart inside the incident window",
              replacementPid != nil && PDFSmoke.wait(5) { live.failure?.contains("restart limit") == true }
                  && live.server == nil && live.web === restartedPage
                  && (live.state["dirty"] as? Bool) == true,
              live.failure ?? "")
        live.window?.close()

        let failedFolder = dir.appendingPathComponent("failed")
        try! fm.createDirectory(at: failedFolder, withIntermediateDirectories: true)
        let failedFile = failedFolder.appendingPathComponent("report.md")
        try! "# Editor stays open\n".write(to: failedFile, atomically: true, encoding: .utf8)
        let kept = Smoke.open(failedFile)
        var failedOpen: Bool?
        let failedStudio = WebStudioController.open(folder: failedFolder, file: "report.md", serveCommand: "false", done: { ok in
            failedOpen = ok
            if let kept, let url = kept.fileURL { AppDelegate.finishSavedHandover(kept, url: url, opened: ok) }
        })
        check("failed studio startup leaves the editor open", PDFSmoke.wait(5) { failedOpen != nil } && failedOpen == false && kept?.windowControllers.isEmpty == false)
        failedStudio.window?.close()
        kept?.close()

        let emptyFolder = dir.appendingPathComponent("empty")
        try! fm.createDirectory(at: emptyFolder, withIntermediateDirectories: true)
        check("the Open Folder panel accepts a generic project folder", AppDelegate.studioFolderHint == "Choose a folder to open as a project.")
        let empty = WebStudioController.open(folder: emptyFolder)
        check("an empty Studio project offers to create its first file",
              PDFSmoke.wait(Settings.number("studioServerTimeout") + 15) {
                  js(empty, "document.querySelector('#projectEmpty')?.hidden") as? Bool == false || empty.failure != nil
              } && empty.failure == nil)
        _ = js(empty, "document.querySelector('#createFirstFile')?.click(); 0")
        check("the first file opens and is created in the empty folder",
              PDFSmoke.wait(8) { empty.currentFileURL?.lastPathComponent == "untitled.md" }
              && fm.fileExists(atPath: emptyFolder.appendingPathComponent("untitled.md").path))
        let pid = empty.server?.lastPid
        let keyed = ["studio", "text"].map { kind in CommandTable.shared.commands.filter { $0.value.key == "⌘W" && $0.value.kinds?.contains(kind) != false }.map(\.key) }
        check("⌘W is Close Tab in the studio, Close elsewhere", keyed == [["file.closeTab"], ["file.close"]], "\(keyed)")
        _ = js(empty, "window.appCommand('newTab'); 0")
        check("... with two tabs it closes one", PDFSmoke.wait(8) { js(empty, "window.__app.tabs.length") as? Int == 2 } && js(empty, "window.appCommand('closeTab'); 0") != nil
              && PDFSmoke.wait(5) { js(empty, "window.__app.tabs.length") as? Int == 1 } && empty.window?.isVisible == true)
        _ = js(empty, "window.appCommand('closeTab'); 0")
        check("... and the last one takes the window with it", PDFSmoke.wait(5) { empty.server == nil })
        check("closing the window stops the server", pid != nil && PDFSmoke.wait(5) { kill(pid!, 0) != 0 }, "pid \(pid.map(String.init) ?? "nil")")
        check("intentional close does not restart the server", empty.server == nil)

        // the page's own self-test, in WebKit
        let t = WebStudioController.open(hash: "selftest-slow4")
        let began = Date()       // its pauses alone are about 50 s at slow4
        _ = PDFSmoke.wait(180) { (js(t, "document.title") as? String).map { $0 == "OK" || $0 == "FAILED" } ?? false }
        let report = (js(t, "(document.querySelector('#selftest')||{}).textContent||''") as? String) ?? ""
        let fails = report.components(separatedBy: "\n").filter { $0.hasPrefix("FAIL") }
        print("     the page's self-test ran \(Int(Date().timeIntervalSince(began))) s")
        if report.isEmpty { print("  stopped after \((js(t, "(window.__selftest||[]).slice(-1).map(x=>window.__selftest.length+' checks, the last: '+x)[0]||'no check'") as? String) ?? "")") }
        if report.isEmpty { print("  no report; title: \((js(t, "document.title") as? String) ?? "")  errors: \((js(t, "(window.__errors||[]).join(' | ')") as? String) ?? "")  body: \((js(t, "document.body.innerText.slice(0,200)") as? String) ?? "")") }
        for f in fails { print(f) }
        if !fails.isEmpty {   // what the page shows, for the failure
            print("  live view ends: \((js(t, "document.querySelector('#live').textContent.slice(-120)") as? String) ?? "")")
            print("  banner: \((js(t, "document.querySelector('#liveBanner').textContent") as? String) ?? "")  mode: \((js(t, "window.__app.settings.renderMode") as? String) ?? "")")
            print("  tabs: \((js(t, "[...document.querySelectorAll('#tabs .tab')].map(x=>x.textContent).join('|')") as? String) ?? "")  side: \((js(t, "document.querySelector('#side').textContent.slice(0,200)") as? String) ?? "")")
        }
        check("the page's self-test passes in WebKit", report.contains("SELFTEST OK"), report.components(separatedBy: "\n").last(where: { $0.hasPrefix("SELFTEST") }) ?? "no report")
        t.window?.close()

        print(failures == 0 ? "web smoke: all ok" : "web smoke: \(failures) FAILED")
        exit(failures == 0 ? 0 : 1)
    }
}
