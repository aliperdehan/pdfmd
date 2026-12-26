import Cocoa

/// Headless benchmark: `pdfmdedit --bench [--mb N | --file F] [--keys N] [--paste-mb N] [--no-highlight] [--tk 1|2]`.
/// The window is never shown (activation policy "prohibited": no Dock icon, no focus). "Paint" is
/// `cacheDisplay` into a bitmap: the text view lays out and draws the visible area, like a screen refresh
/// without the compositor. The numbers compare variants with each other; they are not a CotEditor measurement.
enum Bench {
    static func now() -> UInt64 { DispatchTime.now().uptimeNanoseconds }
    static func ms(since t: UInt64) -> Double { Double(now() - t) / 1e6 }

    static func option(_ name: String, _ args: [String]) -> String? {
        guard let i = args.firstIndex(of: name), i + 1 < args.count else { return nil }
        return args[i + 1]
    }

    /// Deterministic Markdown of about `mb` megabytes: headings, lists, prose, code fences, math, links.
    static func generate(mb: Double) -> String {
        var out = ""
        out.reserveCapacity(Int(mb * 1_000_000) + 4096)
        out += "---\ntitle: Benchmark\nauthor: nobody\n---\n\n"
        var seed: UInt64 = 12345
        func next() -> Int { seed = seed &* 6364136223846793005 &+ 1442695040888963407; return Int(seed >> 33) }
        let words = ["alpha", "beta", "gamma", "delta", "spectrum", "peak", "solvent", "yield", "mixture", "reaction",
                     "table", "figure", "sample", "mass", "mole", "buffer", "titration", "[link](http://x.org)", "`code`", "**bold**", "$x^2$"]
        var section = 0
        while Double(out.utf8.count) < mb * 1_000_000 {
            section += 1
            out += "## Section \(section)\n\n"
            for _ in 0..<(3 + next() % 4) {
                var line = ""
                for _ in 0..<(14 + next() % 30) { line += words[next() % words.count] + " " }
                out += line + "\n\n"
            }
            out += "- first item \(section)\n- second item\n  - nested **item**\n\n"
            out += "```python\nfor i in range(\(section)):\n    print(i)  # not a heading\n```\n\n"
            out += "> a quote with $E=mc^2$ in it\n\n"
        }
        return out
    }

    struct Stats {
        var values: [Double] = []
        mutating func add(_ v: Double) { values.append(v) }
        var line: String {
            guard !values.isEmpty else { return "-" }
            let s = values.sorted()
            func q(_ p: Double) -> Double { s[min(s.count - 1, Int(Double(s.count) * p))] }
            return String(format: "median %.2f  p95 %.2f  max %.2f ms  (n=%d)", q(0.5), q(0.95), s.last!, s.count)
        }
    }

    static func paint(_ parts: EditorParts) {
        let rep = parts.scroll.bitmapImageRepForCachingDisplay(in: parts.scroll.bounds)!
        parts.scroll.cacheDisplay(in: parts.scroll.bounds, to: rep)
    }

    /// What AppKit redraws after a key press: the caret's line (a band three lines high), not the whole window.
    static func paintCaretBand(_ parts: EditorParts) {
        let tv = parts.textView
        guard let window = tv.window else { paint(parts); return }
        let screenRect = tv.firstRect(forCharacterRange: tv.selectedRange(), actualRange: nil)
        let inWindow = window.convertFromScreen(screenRect)
        var band = parts.scroll.convert(inWindow, from: nil)
        band = NSRect(x: 0, y: band.minY - band.height, width: parts.scroll.bounds.width, height: band.height * 3)
        band = band.intersection(parts.scroll.bounds)
        guard !band.isEmpty, let rep = parts.scroll.bitmapImageRepForCachingDisplay(in: band) else { paint(parts); return }
        parts.scroll.cacheDisplay(in: band, to: rep)
    }

    static func peakRSSMB() -> Double {
        var u = rusage(); getrusage(RUSAGE_SELF, &u)
        return Double(u.ru_maxrss) / 1_048_576
    }

    static func run(_ args: [String]) {
        NSApplication.shared.setActivationPolicy(.prohibited)
        let tk2 = (option("--tk", args) ?? String(Settings.int("textKit"))) == "2"
        let highlight = !args.contains("--no-highlight")
        let keys = Int(option("--keys", args) ?? "") ?? 300
        let pasteMB = Double(option("--paste-mb", args) ?? "") ?? 5

        let text: String
        if let f = option("--file", args) {
            text = (try? String(contentsOfFile: f, encoding: .utf8)) ?? ""
            if text.isEmpty { print("cannot read \(f)"); exit(1) }
        } else {
            text = generate(mb: Double(option("--mb", args) ?? "") ?? 10)
        }
        let bytes = text.utf8.count
        let lines = text.utf8.reduce(0) { $0 + ($1 == 0x0A ? 1 : 0) }

        let frame = NSRect(x: 0, y: 0, width: 1100, height: 800)
        let window = NSWindow(contentRect: frame, styleMask: [.titled, .resizable], backing: .buffered, defer: false)
        window.isReleasedWhenClosed = false
        let parts = makeEditor(frame: frame, highlight: highlight, textKit2: tk2)
        window.contentView = parts.scroll
        let tv = parts.textView
        let variant = (tk2 ? "TextKit 2" : "TextKit 1, non-contiguous layout") + (highlight ? ", colours on" : ", colours off")

        print("variant : \(variant)")
        print(String(format: "text    : %.1f MB, %d lines", Double(bytes) / 1e6, lines))

        var t = now()
        tv.string = text
        let tSet = ms(since: t)
        t = now(); paint(parts); let tFirst = ms(since: t)
        t = now(); parts.highlighter?.highlightNow(); let tHigh = ms(since: t)
        print(String(format: "open    : set text %.1f ms, first layout+paint %.1f ms, first colour pass %.1f ms", tSet, tFirst, tHigh))

        func jump(to fraction: Double, _ label: String) {
            let n = (tv.string as NSString).length
            let loc = Int(Double(n) * fraction)
            let line = (tv.string as NSString).lineRange(for: NSRange(location: min(loc, n - 1), length: 0))
            let t0 = now()
            tv.setSelectedRange(NSRange(location: line.location, length: 0))
            tv.scrollRangeToVisible(NSRange(location: line.location, length: 0))
            paint(parts)
            let tScroll = ms(since: t0)
            let t1 = now(); parts.highlighter?.highlightNow(); let tCol = ms(since: t1)
            print(String(format: "jump    : %-8s layout+paint %.1f ms, colour pass %.1f ms", (label as NSString).utf8String!, tScroll, tCol))
        }
        jump(to: 0.5, "middle")
        jump(to: 0.99, "end")
        jump(to: 0.5, "middle")

        // typing: one character at the caret, then layout + paint, like a key press followed by a screen refresh
        var keyStats = Stats(), highStats = Stats()
        for k in 0..<keys {
            let t0 = now()
            tv.insertText(k % 7 == 6 ? "\n" : "x", replacementRange: NSRange(location: NSNotFound, length: 0))
            paintCaretBand(parts)
            keyStats.add(ms(since: t0))
            if k % 10 == 9 {   // the debounced colour pass, run explicitly so that it is timed
                let t1 = now(); parts.highlighter?.highlightNow(); highStats.add(ms(since: t1))
            }
        }
        print("typing  : \(keyStats.line)   [insert + repaint of the caret line]")
        if highlight { print("colours : pass after typing: \(highStats.line)") }

        // a big paste at the caret
        let chunk = generate(mb: pasteMB)
        let t2 = now()
        tv.insertText(chunk, replacementRange: NSRange(location: NSNotFound, length: 0))
        let tIns = ms(since: t2)
        paint(parts)
        let tPaste = ms(since: t2)
        let t3 = now(); parts.highlighter?.highlightNow(); let tPasteHigh = ms(since: t3)
        print(String(format: "paste   : %.0f MB: insert %.1f ms, insert+paint %.1f ms, colour pass %.1f ms", pasteMB, tIns, tPaste, tPasteHigh))

        // typing again after the paste
        var afterStats = Stats()
        for _ in 0..<min(keys, 100) {
            let t0 = now()
            tv.insertText("y", replacementRange: NSRange(location: NSNotFound, length: 0))
            paintCaretBand(parts)
            afterStats.add(ms(since: t0))
        }
        print("typing after paste: \(afterStats.line)")

        // scrolling through the document in screen-sized steps
        var scrollStats = Stats()
        let clip = parts.scroll.contentView
        var y: CGFloat = 0
        for _ in 0..<60 {
            let t0 = now()
            clip.scroll(to: NSPoint(x: 0, y: y))
            parts.scroll.reflectScrolledClipView(clip)
            paint(parts)
            scrollStats.add(ms(since: t0))
            y += 700
        }
        print("scrolling (60 screens): \(scrollStats.line)")
        print(String(format: "peak memory: %.0f MB", peakRSSMB()))
        let engineNow = tv.textLayoutManager != nil ? 2 : 1
        print("text engine at the end: \(engineNow)" + (engineNow == (tk2 ? 2 : 1) ? "" : "   <-- FELL BACK, the numbers above are not for the engine asked for"))
    }
}

/// `pdfmdedit --smoke FILE`: opens FILE through the real document path (NSDocumentController, window controller)
/// without ever showing a window (it asserts so), edits it, scrolls it, and checks that the colours stay on screen and the bytes saved are right.
/// `pdfmdedit --smoke-save DIR`: real saves to disk of files with different extensions and encodings (the files are created in DIR).
enum Smoke {
    static func spin(_ seconds: Double) { RunLoop.current.run(until: Date().addingTimeInterval(seconds)) }

    static func open(_ url: URL) -> EditorDocument? {
        var result: EditorDocument?
        var done = false
        // display: false, and the window controller is made by hand and never shown: display: true put real windows on
        // the author's screen (an app with the "prohibited" policy cannot be activated, so they could not be closed).
        NSDocumentController.shared.openDocument(withContentsOf: url, display: false) { doc, _, error in
            result = doc as? EditorDocument
            if let error { print("open error: \(error)") }
            done = true
        }
        while !done { spin(0.05) }
        if let doc = result, doc.windowControllers.isEmpty { doc.makeWindowControllers() }
        return result
    }

    /// `--smoke-tabs`: command T makes a new document as a tab of the window it is pressed in, not a window; command N stays a window; the
    /// menu items that AppKit's tab commands need are answered by a window; a tab closed leaves the other one alone.
    static func tabs() {
        NSApplication.shared.setActivationPolicy(.prohibited)
        _ = DocController()
        var failures = 0
        func check(_ name: String, _ ok: Bool, _ detail: String = "") {
            print("\(ok ? "ok  " : "FAIL") \(name) \(detail)")
            if !ok { failures += 1 }
        }
        guard let first = (try? NSDocumentController.shared.openUntitledDocumentAndDisplay(false)) as? EditorDocument else { print("FAIL no untitled document"); exit(1) }
        if first.windowControllers.isEmpty { first.makeWindowControllers() }
        guard let w1 = first.windowControllers.first?.window else { print("FAIL no window"); exit(1) }
        check("document windows share the tab group", w1.tabbingIdentifier == AppDelegate.tabGroup)
        check("a window alone has no tabs to show", (w1.tabbedWindows?.count ?? 1) <= 1)
        let w2 = AppDelegate.newTab(next: w1, show: false)
        spin(0.3)
        check("command T made a second window", w2 != nil && w2 !== w1)
        check("it is a tab of the first", w1.tabbedWindows?.count == 2 && w1.tabbedWindows?.contains { $0 === w2 } == true, "\(w1.tabbedWindows?.count ?? -1)")
        check("it is a new empty document", (w2?.windowController?.document as? EditorDocument).map { $0 !== first && $0.fileURL == nil } == true)
        let place = w1.frame
        w1.stepAside(from: [w2!])
        check("a tab stays where its window is", w1.frame == place)
        func plain() -> NSWindow { NSWindow(contentRect: NSRect(x: 200, y: 300, width: 500, height: 300), styleMask: [.titled], backing: .buffered, defer: true) }
        let a = plain(), b = plain(), c = plain(), far = plain()
        far.setFrameOrigin(NSPoint(x: 420, y: 340))
        let room = NSRect(x: 0, y: 0, width: 1400, height: 800)
        b.stepAside(from: [a, far], on: room); c.stepAside(from: [a, b, far], on: room)
        check("a window that would open over another steps down and to the right", b.frame.minX > a.frame.minX && b.frame.maxY < a.frame.maxY && b.frame.size == a.frame.size, "\(a.frame) \(b.frame)")
        check("... and the third past the second", c.frame.minX > b.frame.minX && c.frame.maxY < b.frame.maxY, "\(c.frame)")
        let free = far.frame
        far.stepAside(from: [a, b, c], on: room)
        check("one with a place of its own stays there", far.frame == free)
        let low = plain(), under = plain()
        low.setFrameOrigin(NSPoint(x: 880, y: 10)); under.setFrameOrigin(NSPoint(x: 880, y: 10))
        under.stepAside(from: [low], on: room)
        check("at the end of the screen it starts again at the top and the left", under.frame.minX == 0 && under.frame.maxY == 800, "\(under.frame)")
        let w3 = AppDelegate.newTab(next: w2, show: false)
        spin(0.3)
        check("a tab of a tab joins the same window", w3 != nil && w1.tabbedWindows?.count == 3, "\(w1.tabbedWindows?.count ?? -1)")
        w3?.close()
        spin(0.3)
        check("closing a tab leaves the others", w1.tabbedWindows?.count == 2, "\(w1.tabbedWindows?.count ?? -1)")
        // sidebar and result belong to the window, whichever tab is in front
        if let c1 = w1.windowController as? EditorWindowController, let c2 = w2?.windowController as? EditorWindowController {
            func lay() { for c in [c1, c2] { c.window?.contentView?.layoutSubtreeIfNeeded() } }
            func panes(_ c: EditorWindowController) -> String { lay(); let l = c.shownPanes; return "\(l.sidebar ? Int(l.sidebarWidth.rounded()) : 0) \(l.result ? Int(l.resultWidth.rounded()) : 0)" }
            let kept = ["sidebarWidth", "studioPaneWidth", "sidebarShown"].map { ($0, Settings.store.object(forKey: $0)) }
            w1.setFrame(NSRect(x: 60, y: 60, width: 1000, height: 600), display: false)
            _ = AppDelegate.selectTab(1, in: w1)
            c1.split.setSidebar(true, animated: false, width: 250)
            c1.studio.show(growWindow: true); c1.split.setResultWidth(330)
            check("the other tab shows nothing of it while it is behind", c2.studio.pane == nil, panes(c2))
            _ = AppDelegate.selectTab(2, in: w1)
            check("it has sidebar and result as wide as the first once it is in front", panes(c2) == panes(c1) && panes(c2) == "250 330", "\(panes(c1)) | \(panes(c2))")
            check("the window has one size", w2?.frame.size == w1.frame.size, "\(w1.frame) \(w2?.frame ?? .zero)")
            let w4 = AppDelegate.newTab(next: w2, show: false), c4 = w4?.windowController as? EditorWindowController
            w4?.contentView?.layoutSubtreeIfNeeded()
            check("a new tab opens with both", c4.map(panes) == "250 330", c4.map(panes) ?? "none")
            let wide = w1.frame.width, grown = c4?.studio.grewBy ?? -1
            c4?.studio.hide()
            check("hidden in the new tab: the window gives back what it had grown by in the first", w4.map { abs($0.frame.width - (wide - grown)) < 1 } == true, "\(wide) - \(grown) = \(w4?.frame.width ?? 0)")
            c4?.split.setSidebar(false, animated: false)
            w4?.close(); spin(0.3)
            _ = AppDelegate.selectTab(1, in: w1)
            check("... and the tab after it has neither, although the other one was closed", panes(c1) == "0 0" && c1.studio.grewBy == 0, panes(c1))
            for (key, value) in kept { value == nil ? Settings.remove([key]) : Settings.set(key, value) }
        } else { check("both tabs are editors", false) }
        check("command-1 picks the first tab", AppDelegate.selectTab(1, in: w1) && w1.tabGroup?.selectedWindow === w1)
        check("command-2 picks the second tab", AppDelegate.selectTab(2, in: w1) && w1.tabGroup?.selectedWindow === w2)
        check("a number past the last tab does nothing", !AppDelegate.selectTab(5, in: w1) && w1.tabGroup?.selectedWindow === w2)
        check("the menu's tab items and the mode switch are answered by the app", AppDelegate.instancesRespond(to: Selector(("selectTabNumber:"))) && AppDelegate.instancesRespond(to: Selector(("switchMode:"))))
        for s in ["toggleTabBar:", "toggleTabOverview:", "mergeAllWindows:", "moveTabToNewWindow:", "selectNextTab:", "selectPreviousTab:"] {
            check("a window answers \(s)", NSWindow.instancesRespond(to: Selector(s)))
        }
        check("the settings keep tabs from forcing themselves: no setting makes every window a tab", w1.tabbingMode == .automatic, "\(w1.tabbingMode.rawValue)")

        // the real menu: the key press goes through the main menu's own key-equivalent search, the way a keyboard does it
        // command-9 is one menu item: AppKit gives a key to the FIRST item that has it and does nothing when that one is off (tried: two items
        // with the key, one on and one off, do not work in either order), so View > Zoom to Fit is also the "Last Tab" of the other windows
        let app = AppDelegate()
        NSApp.delegate = app
        app.buildMenus()
        let nine = app.mainMenu9()
        check("exactly one menu item carries command-9", nine == ["Zoom to Fit"], "\(nine)")
        var zoomItem: NSMenuItem?
        func find(_ m: NSMenu) { for i in m.items { if i.action == #selector(AppDelegate.fitPage(_:)) { zoomItem = i }; if let s = i.submenu { find(s) } } }
        find(NSApp.mainMenu!)
        check("the application delegate answers it (the PDF window answers it before)", AppDelegate.instancesRespond(to: #selector(AppDelegate.fitPage(_:))) && zoomItem != nil)
        check("in a window that is not a PDF viewer the item is called Last Tab", zoomItem.map { _ = app.validateMenuItem($0); return $0.title == "Last Tab" } == true, zoomItem?.title ?? "")
        var numbered: [NSMenuItem] = []
        func collect(_ m: NSMenu) { for i in m.items { if i.title.hasPrefix("Tab "), i.action == Selector(("selectTabNumber:")) { numbered.append(i) }; if let s = i.submenu { collect(s) } } }
        collect(NSApp.mainMenu!)
        check("Tab 1 to Tab 8 are in the menu with the command key", numbered.count == 8 && numbered.allSatisfy { $0.keyEquivalentModifierMask.intersection(.deviceIndependentFlagsMask) == .command && $0.keyEquivalent == String($0.tag) }, "\(numbered.count)")
        let switchItem = app.switchItem!
        check("the mode switch has the setting's default key, control-command-S", switchItem.keyEquivalent == "s" && switchItem.keyEquivalentModifierMask == [.control, .command])
        Settings.set("keySwitchMode", "⌥⌘J"); app.showCommands(for: "text")
        check("a new shortcut in the setting is put on the menu item", switchItem.keyEquivalent == "j" && switchItem.keyEquivalentModifierMask == [.option, .command])
        Settings.set("keySwitchMode", "⌘R"); app.showCommands(for: "text")
        check("a key another item has is not taken", switchItem.keyEquivalent == "s" && Shortcuts.current().refused["window.switchMode"] == "view.reload")
        Settings.set("keySwitchMode", "⌥⌘K"); app.showCommands(for: "text")
        check("nor one that a command of another kind of window has", switchItem.keyEquivalent == "s" && Shortcuts.current().refused["window.switchMode"] == "insert.calculation")
        // the menu bar shows the commands of the window in front, and a key stands on one item only
        func visible(_ m: NSMenu) -> [NSMenuItem] { m.items.filter { !$0.isHidden }.flatMap { [$0] + ($0.submenu.map(visible) ?? []) } }
        for (kind, menus, there, gone) in [("text", "Colophon File Edit View Insert Format Window Help", "Wrap Lines", "Thumbnails"), ("pdf", "Colophon File Edit View Window Help", "Thumbnails", "Wrap Lines"),
                                           ("html", "Colophon File Edit View Window Help", "Show Source", "Build"), ("studio", "Colophon File Edit View Insert Format Window Help", "Calculation", "Show Preview")] {
            app.showCommands(for: kind)
            let tops = NSApp.mainMenu!.items.filter { !$0.isHidden }, all = visible(NSApp.mainMenu!), titles = all.map(\.title)
            check("\(kind): its menus and commands", tops.compactMap { $0.submenu?.title }.joined(separator: " ") == menus && titles.contains(there) && !titles.contains(gone), "\(tops.compactMap { $0.submenu?.title })")
            var keys: [String: Int] = [:]
            func count(_ m: NSMenu) { for i in m.items { if !i.keyEquivalent.isEmpty { keys["\(i.keyEquivalentModifierMask.rawValue) \(i.keyEquivalent)", default: 0] += 1 }; i.submenu.map(count) } }
            count(NSApp.mainMenu!)
            check("\(kind): no key stands on two items, hidden ones included", !keys.isEmpty && keys.values.allSatisfy { $0 == 1 }, "\(keys.filter { $0.value > 1 })")
            let rows = tops.filter { $0.submenu !== NSApp.helpMenu }.map { $0.submenu!.items.filter { !$0.isHidden }.map(\.isSeparatorItem) }
            check("\(kind): no line at an end or beside another", rows.allSatisfy { !$0.isEmpty && !$0.first! && !$0.last! && !zip($0, $0.dropFirst()).contains { $0 && $1 } })
        }
        check("macOS has a menu for its services and one for its search over the menu rows", NSApp.servicesMenu?.supermenu?.title == "Colophon" && NSApp.helpMenu?.supermenu === NSApp.mainMenu, "\(NSApp.servicesMenu?.supermenu?.title ?? "none")")
        // the menus as macOS itself refreshes them before they open: what is off here is off for the person too
        func refreshed(_ kind: String) -> [String] {
            app.showCommands(for: kind)
            var on: [String] = []
            func go(_ m: NSMenu) { m.update(); for i in m.items where !i.isHidden { if i.isEnabled, i.submenu == nil, !i.isSeparatorItem { on.append(i.title) }; i.submenu.map(go) } }
            go(NSApp.mainMenu!)
            return on
        }
        for kind in ["text", "pdf", "html", "studio"] {
            let on = refreshed(kind)
            check("\(kind): New, Open… and Open Folder in Studio… can be chosen", ["New", "Open…", "Open Folder in Studio…"].allSatisfy(on.contains), "\(on)")
        }
        final class Panel: NSOpenPanel {     // shows nothing, only says which types it was given
            var limits: [String]?
            override func begin(completionHandler handler: @escaping (NSApplication.ModalResponse) -> Void) { limits = allowedContentTypes.map(\.identifier); handler(.cancel) }
        }
        let panel = Panel()
        NSDocumentController.shared.beginOpenPanel(panel, forTypes: ["com.adobe.pdf"]) { _ in }
        check("Open… offers every file, not only the types the app declares", PDFSmoke.wait(2) { panel.limits != nil } && panel.limits == [], "\(panel.limits.map(\.description) ?? "the panel was not begun")")
        func holder(of key: String) -> String? { var found: String?; func look(_ m: NSMenu) { for i in m.items { if i.keyEquivalent == key, i.keyEquivalentModifierMask == [.option, .command] { found = i.title }; i.submenu.map(look) } }; look(NSApp.mainMenu!); return found }
        let inStudio = holder(of: "t"); app.showCommands(for: "pdf"); let inPDF = holder(of: "t"); app.showCommands(for: "text")
        check("option-command-T is a table where text is written and the side bar of a PDF", inStudio == "Table…" && inPDF == "Hide Sidebar" && holder(of: "t") == "Table…", "\(inStudio ?? "nil") \(inPDF ?? "nil")")
        Settings.set("keySwitchMode", "none"); app.showCommands(for: "text")
        check("none leaves the item without a key", switchItem.keyEquivalent.isEmpty)
        Settings.set("keySwitchMode", nil); app.showCommands(for: "text")
        check("the setting removed: the default again", switchItem.keyEquivalent == "s")
        check("a file of parts/ belongs to the project above", StudioServer.projectFolder(of: URL(fileURLWithPath: "/x/LR8/parts/40-calculations.md")).path == "/x/LR8" && StudioServer.projectFolder(of: URL(fileURLWithPath: "/x/LR8/report.md")).path == "/x/LR8")
        check("the server's JSON line is found among other output", StudioServer.announced(in: "Last login\nnoise {\n{\"api\": 1, \"url\": \"http://127.0.0.1:5/?t=a\"}\n")?.url.absoluteString == "http://127.0.0.1:5/?t=a")
        print(failures == 0 ? "TABS SMOKE OK" : "TABS SMOKE FAILED (\(failures))")
        exit(failures == 0 ? 0 : 1)
    }

    /// `--smoke-keys tests/fixtures/shortcut-cases.json`: own shortcuts against the table, by the cases that the page's keys.js reads too; how a key is
    /// written and pressed; the menu bar, the Settings window and what is refused.
    static func keys(_ path: String) {
        NSApplication.shared.setActivationPolicy(.prohibited)
        _ = DocController()
        var failures = 0
        func check(_ name: String, _ ok: Bool, _ detail: String = "") { print("\(ok ? "ok  " : "FAIL") \(name) \(detail)"); if !ok { failures += 1 } }
        guard let root = (try? Data(contentsOf: URL(fileURLWithPath: path))).flatMap({ try? JSONSerialization.jsonObject(with: $0) }) as? [String: Any],
              let list = root["commands"] as? [[String: Any]], let cases = root["cases"] as? [[String: Any]], let taken = root["taken"] as? [String] else { print("FAIL no cases in \(path)"); exit(1) }
        let commands = list.map { (id: $0["id"] as! String, key: $0["mac"] as? String ?? "", kinds: $0["in"] as? [String]) }
        for c in cases {
            let changed = c["changed"] as! [String: String], got = Shortcuts.inForce(commands, own: c["own"] as! [String: String], taken: taken)
            check(c["what"] as! String, got.keys == Dictionary(uniqueKeysWithValues: commands.map { ($0.id, changed[$0.id] ?? $0.key) }) && got.refused == c["refused"] as! [String: String], "\(got.refused)")
        }
        for (text, key) in [("option+cmd+b", "⌥⌘B"), ("cmd-shift-return", "⇧⌘Return"), ("⌘↩", "⌘Return"), ("⌘⌥b", "⌥⌘B"), ("cmd+-", "⌘-"), ("⌘+", "⌘+"), ("ctrl f5", "⌃F5"), ("f5", "F5"), ("⌘/", "⌘/"),
                            ("b", nil), ("shift+b", nil), ("cmd", nil), ("", nil), ("cmd+b+c", nil), ("⌘Nonsense", nil)] as [(String, String?)] {
            check("“\(text)” is \(key ?? "no key")", Shortcuts.written(text) == key, Shortcuts.written(text) ?? "nil")
        }
        for r in Shortcuts.rows where !r.key.isEmpty { if Shortcuts.written(r.key) != r.key || CommandTable.menuKey(r.key) == nil { check("the table's key of \(r.id) reads back", false, r.key) } }
        func event(_ chars: String, _ code: UInt16, _ mods: NSEvent.ModifierFlags) -> NSEvent {
            NSEvent.keyEvent(with: .keyDown, location: .zero, modifierFlags: mods, timestamp: 0, windowNumber: 0, context: nil, characters: chars, charactersIgnoringModifiers: chars, isARepeat: false, keyCode: code)!
        }
        for (what, e, key) in [("⌥⌘B", event("b", 11, [.option, .command]), "⌥⌘B"), ("on a Russian layout", event("и", 11, [.command]), "⌘B"), ("⇧⌘/ comes as ?", event("?", 44, [.shift, .command]), "⇧⌘/"),
                               ("Return", event("\r", 36, [.command]), "⌘Return"), ("the Y key of a German keyboard is Z's", event("z", 16, [.command]), "⌘Z"), ("a letter alone", event("b", 11, []), nil)] as [(String, NSEvent, String?)] {
            check("pressed: \(what)", Shortcuts.pressed(e) == key, Shortcuts.pressed(e) ?? "nil")
        }

        // the menu bar and the Settings window
        let app = AppDelegate()
        NSApp.delegate = app
        app.buildMenus(); app.showCommands(for: "studio")
        func item(_ id: String) -> NSMenuItem? { func look(_ m: NSMenu) -> NSMenuItem? { for i in m.items { if i.identifier?.rawValue == id { return i }; if let f = i.submenu.flatMap(look) { return f } }; return nil }; return look(NSApp.mainMenu!) }
        func on(_ id: String) -> String { item(id).map { "\($0.keyEquivalentModifierMask.rawValue >> 17) \($0.keyEquivalent)" } ?? "" }
        let prefs = PreferencesController()
        var said: [String] = []
        prefs.validationAlert = { said.append($0) }
        func field(_ id: String) -> KeyField { prefs.controls["shortcut." + id] as! KeyField }
        check("a row for every command, and one for the switch", Shortcuts.rows.count > 70 && Shortcuts.rows.allSatisfy { prefs.controls[$0.setting] is KeyField })
        field("format.bold").take(event("b", 11, [.option, .command]))
        check("⌥⌘B is the Div's: refused, with its name", said.last?.contains("“Div") == true && Settings.store.string(forKey: "shortcut.format.bold") == nil && field("format.bold").title == "⌘B", said.last ?? "")
        field("format.bold").take(event("j", 38, [.option, .command])); app.showCommands(for: "studio")
        check("a free key is stored, shown and on the menu item", Settings.store.string(forKey: "shortcut.format.bold") == "⌥⌘J" && field("format.bold").title == "⌥⌘J" && on("format.bold") == "12 j", on("format.bold"))
        field("format.italic").take(event("b", 11, [.command]))
        check("only a changed row offers Default", prefs.controls["default.shortcut.format.bold"]!.isHidden == false && prefs.controls["default.shortcut.format.italic"]!.isHidden == false && prefs.controls["default.shortcut.file.save"]!.isHidden)
        check("the key it gave up can go to another", Settings.store.string(forKey: "shortcut.format.italic") == "⌘B")
        let back = prefs.controls["default.shortcut.format.bold"]!
        said = []; _ = back.sendAction(back.action, to: back.target)
        check("Default is refused while another has that key", said.last?.contains("“Italic”") == true && Settings.store.string(forKey: "shortcut.format.bold") == "⌥⌘J", said.last ?? "")
        field("format.italic").take(event("\u{7F}", 51, [])); app.showCommands(for: "studio")
        check("Delete takes a key away", Settings.store.string(forKey: "shortcut.format.italic") == "none" && on("format.italic") == "0 " && field("format.italic").title == "–", on("format.italic"))
        said = []; _ = back.sendAction(back.action, to: back.target); app.showCommands(for: "studio")
        check("then Default works", said.isEmpty && Settings.store.string(forKey: "shortcut.format.bold") == nil && on("format.bold") == "8 b", on("format.bold"))
        field("file.save").take(event("3", 20, [.command]))
        check("a tab's key is refused", said.last?.contains("picks a tab") == true && field("file.save").title == "⌘S", said.last ?? "")
        field("format.bold").wait(); let waiting = field("format.bold").waits; field("format.bold").take(event("\u{1B}", 53, []))
        check("Esc leaves it as it was", waiting && !field("format.bold").waits && field("format.bold").title == "⌘B")
        let restore = prefs.controls["restore.Shortcuts"]!
        _ = restore.sendAction(restore.action, to: restore.target)
        check("Restore defaults forgets them all", Shortcuts.own().isEmpty && field("format.italic").title == "⌘I")
        print(failures == 0 ? "KEYS SMOKE OK" : "KEYS SMOKE FAILED (\(failures))")
        exit(failures == 0 ? 0 : 1)
    }

    /// `--smoke-untitled`: a new, empty document is not "edited"; one that was typed in and deleted again closes without asking; one with
    /// text in it still would ask.
    static func untitled() {
        NSApplication.shared.setActivationPolicy(.prohibited)
        _ = DocController()
        var failures = 0
        func check(_ name: String, _ ok: Bool, _ detail: String = "") {
            print("\(ok ? "ok  " : "FAIL") \(name) \(detail)")
            if !ok { failures += 1 }
        }
        final class Answer: NSObject {
            var shouldClose: Bool?
            @objc func document(_ doc: NSDocument, shouldClose: Bool, contextInfo: UnsafeMutableRawPointer?) { self.shouldClose = shouldClose }
        }
        guard let doc = (try? NSDocumentController.shared.openUntitledDocumentAndDisplay(false)) as? EditorDocument else { print("FAIL no untitled document"); exit(1) }
        if doc.windowControllers.isEmpty { doc.makeWindowControllers() }
        spin(0.8)
        check("a new document has no file", doc.fileURL == nil)
        check("a new, empty document is not edited", !doc.isDocumentEdited)
        if let tv = doc.controller?.parts.textView {
            tv.insertText("x", replacementRange: NSRange(location: 0, length: 0))
            spin(0.4)
            check("typing makes it edited", doc.isDocumentEdited)
            tv.insertText("", replacementRange: NSRange(location: 0, length: 1))   // deleted by hand, not undone
            spin(0.4)
            let answer = Answer()
            doc.canClose(withDelegate: answer, shouldClose: #selector(Answer.document(_:shouldClose:contextInfo:)), contextInfo: nil)
            spin(0.3)
            check("typed and deleted again: it is empty and closes without asking", tv.string.isEmpty && answer.shouldClose == true, "answer \(String(describing: answer.shouldClose))")
        }
        // the name of a new document: Untitled.md in the save panel, adjustable
        check("a new document is called Untitled", doc.displayName == "Untitled", doc.displayName ?? "nil")
        let panel = NSSavePanel()
        check("the save panel proposes Untitled.md", doc.prepareSavePanel(panel) && panel.nameFieldStringValue == "Untitled.md" && !panel.isExtensionHidden, panel.nameFieldStringValue)
        check("a name typed without an extension gets .md, another extension stays", panel.allowedContentTypes.first?.preferredFilenameExtension == "md" && panel.allowsOtherFileTypes)
        // (the panel is a view service in another process: the selection of its name field cannot be read here; AppKit selects the name before the shown extension)
        Settings.set("newFileName", "Note"); Settings.set("newFileExtension", ".txt")
        let other = NSSavePanel()
        check("the stub name and extension are settings", doc.displayName == "Note" && doc.prepareSavePanel(other) && other.nameFieldStringValue == "Note.txt", other.nameFieldStringValue)
        Settings.set("newFileExtension", "none")
        let bare = NSSavePanel()
        check("no extension: the name is proposed as it is", doc.prepareSavePanel(bare) && bare.nameFieldStringValue == "Note", bare.nameFieldStringValue)
        Settings.store.removeObject(forKey: "newFileName"); Settings.store.removeObject(forKey: "newFileExtension")
        doc.close()
        // the hand-over of an unsaved new file to the studio (control-command-S): the window closes only when it still holds what the
        // studio took; text typed while the studio was starting keeps it open, edited
        for typedMeanwhile in [false, true] {
            guard let d = (try? NSDocumentController.shared.openUntitledDocumentAndDisplay(false)) as? EditorDocument else { check("an untitled document for the hand-over", false); continue }
            if d.windowControllers.isEmpty { d.makeWindowControllers() }
            guard let tv = d.controller?.parts.textView else { check("an editor for the hand-over", false); continue }
            tv.insertText("Handed over.", replacementRange: NSRange(location: 0, length: 0))
            spin(0.3)
            let sent = d.controller?.currentString() ?? ""
            if typedMeanwhile { tv.insertText(" Typed meanwhile.", replacementRange: NSRange(location: (tv.string as NSString).length, length: 0)); spin(0.3) }
            let closed = AppDelegate.finishHandover(d, sent: sent, taken: true, quiet: true)
            if typedMeanwhile {
                check("hand-over: text typed while the studio started keeps the window open and edited", !closed && !d.windowControllers.isEmpty && d.isDocumentEdited && tv.string.hasSuffix("Typed meanwhile."), "closed \(closed)")
                d.updateChangeCount(.changeCleared); d.close()
            } else {
                check("hand-over: an unchanged window closes", closed && d.windowControllers.isEmpty, "closed \(closed)")
            }
        }
        print(failures == 0 ? "UNTITLED SMOKE OK" : "UNTITLED SMOKE FAILED (\(failures))")
        exit(failures == 0 ? 0 : 1)
    }

    static func openHTML(_ url: URL) -> HTMLViewerDocument? {
        var result: HTMLViewerDocument?
        var done = false
        NSDocumentController.shared.openDocument(withContentsOf: url, display: false) { doc, _, _ in result = doc as? HTMLViewerDocument; done = true }
        while !done { spin(0.05) }
        if let doc = result, doc.windowControllers.isEmpty { doc.makeWindowControllers() }
        return result
    }

    /// Pixels that are neither the background, nor the plain text, nor an anti-aliased blend of the two: the syntax colours.
    /// (A saturation threshold cannot do it: a light theme has dark, nearly grey syntax colours on a pale background.)
    /// The distance is measured from the straight line in RGB between the background and the text colour, in 0...255 units.
    static let notTextDistance = 28.0

    static func colouredPixels(_ scroll: NSScrollView) -> Int {
        guard let rep = scroll.bitmapImageRepForCachingDisplay(in: scroll.bounds) else { return -1 }
        scroll.cacheDisplay(in: scroll.bounds, to: rep)
        func rgb(_ c: NSColor) -> [Double] {
            var out: [Double] = [0, 0, 0]
            scroll.effectiveAppearance.performAsCurrentDrawingAppearance {
                if let d = c.usingColorSpace(.deviceRGB) { out = [d.redComponent * 255, d.greenComponent * 255, d.blueComponent * 255] }
            }
            return out
        }
        let bg = rgb(Palette.background), fg = rgb(Palette.text)
        let axis = zip(fg, bg).map { $0 - $1 }
        let axisLen2 = axis.reduce(0) { $0 + $1 * $1 }
        func coloured(_ x: Int, _ y: Int) -> Bool {
            guard let c = rep.colorAt(x: x, y: y)?.usingColorSpace(.deviceRGB) else { return false }
            let p = [c.redComponent * 255, c.greenComponent * 255, c.blueComponent * 255]
            let rel = zip(p, bg).map { $0 - $1 }
            let t = axisLen2 > 0 ? max(0, min(1, zip(rel, axis).reduce(0) { $0 + $1.0 * $1.1 } / axisLen2)) : 0
            let dist = (0..<3).reduce(0.0) { $0 + pow(rel[$1] - t * axis[$1], 2) }.squareRoot()
            return dist > notTextDistance
        }
        guard let data = rep.bitmapData, !rep.isPlanar, rep.bitsPerPixel == 32 else { return -1 }
        var n = 0, known: [UInt32: Bool] = [:]          // most pixels are one of a few colours, and asking AppKit for one is slow
        for y in 0..<rep.pixelsHigh { for x in 0..<rep.pixelsWide {
            let raw = UnsafeRawPointer(data).loadUnaligned(fromByteOffset: y * rep.bytesPerRow + x * 4, as: UInt32.self)
            if known[raw] == nil { known[raw] = coloured(x, y) }
            if known[raw] == true { n += 1 }
        } }
        return n
    }

    static func scroll(_ parts: EditorParts, to y: CGFloat) {
        parts.scroll.contentView.scroll(to: NSPoint(x: parts.scroll.contentView.bounds.minX, y: y))     // the text begins right of the line numbers, not at 0
        parts.scroll.reflectScrolledClipView(parts.scroll.contentView)
        spin(Double(Settings.int("scrollDelayMs") + Settings.int("highlightDelayMs")) / 1000 + 0.2)   // the debounced colour pass runs
    }

    static func run(_ path: String) {
        NSApplication.shared.setActivationPolicy(.prohibited)
        if let i = CommandLine.arguments.firstIndex(of: "--appearance"), i + 1 < CommandLine.arguments.count {
            NSApplication.shared.appearance = NSAppearance(named: CommandLine.arguments[i + 1] == "dark" ? .darkAqua : .aqua)
        }
        let started = Bench.now()
        let url = URL(fileURLWithPath: path)
        guard let doc = open(url), let controller = doc.controller else { print("FAIL open"); exit(1) }
        let parts = controller.parts!
        let engine = parts.textView.textLayoutManager != nil ? 2 : 1
        print(String(format: "open document + window + first colours: %.0f ms (after the app object exists; process start not included)", Bench.ms(since: started)))
        print("appearance \(NSApplication.shared.effectiveAppearance.name.rawValue), theme \(Palette.lightTheme?.name ?? "none") / \(Palette.darkTheme?.name ?? "none")")
        print("window visible: \(controller.window?.isVisible ?? false)  (must be false: a smoke test never shows a window)")
        if controller.window?.isVisible == true { print("FAIL a window was shown"); exit(1) }
        print("text engine \(engine), window controllers \(doc.windowControllers.count), title \(controller.window?.title ?? "-")")
        parts.scroll.frame = NSRect(x: 0, y: 0, width: 900, height: 700)
        parts.highlighter?.highlightNow()
        var failures = 0
        func check(_ name: String, _ ok: Bool, _ detail: String = "") {
            print("\(ok ? "ok  " : "FAIL") \(name) \(detail)")
            if !ok { failures += 1 }
        }

        // what is really painted: a pixel in the empty margin of the text view, against the theme's background
        if let rep = parts.scroll.bitmapImageRepForCachingDisplay(in: parts.scroll.bounds) {
            parts.scroll.cacheDisplay(in: parts.scroll.bounds, to: rep)
            func hex(_ c: NSColor?) -> String {
                guard let d = c?.usingColorSpace(.sRGB) else { return "?" }
                return String(format: "#%02x%02x%02x", Int(round(d.redComponent * 255)), Int(round(d.greenComponent * 255)), Int(round(d.blueComponent * 255)))
            }
            var expected = "?"
            parts.scroll.effectiveAppearance.performAsCurrentDrawingAppearance { expected = hex(Palette.background) }
            let painted = [hex(rep.colorAt(x: 3, y: rep.pixelsHigh - 3)), hex(rep.colorAt(x: rep.pixelsWide - 30, y: rep.pixelsHigh - 3)), hex(rep.colorAt(x: 3, y: 3))]
            // information only: a bitmap taken of a view inside a (hidden) window reads lighter than the colour, also for the system's
            // own colours (30 reads as 40 in dark mode), so it cannot be compared with the theme's hex
            print("info background: theme \(expected), read back \(painted.first ?? "?") (a read-back inside a window is not exact)")
        }

        let original = try! Data(contentsOf: url)
        var first = colouredPixels(parts.scroll), before = -1
        for _ in 0..<20 where first != before { spin(0.1); (before, first) = (first, colouredPixels(parts.scroll)) }      // a slow machine still draws: until two counts agree
        check("colours on screen after load", first > 0, "(\(first) px)")
        check("round trip identical", (try! doc.data(ofType: "Markdown and text")) == original)

        // (a) an edit, then the debounced pass, then a repaint
        parts.textView.insertText("\n\n# New heading\n\n", replacementRange: NSRange(location: 0, length: 0))
        spin(Double(Settings.int("highlightDelayMs")) / 1000 + 0.3)
        let afterEdit = colouredPixels(parts.scroll)
        check("colours after an edit", afterEdit * 10 >= first * 7, "(\(afterEdit) px, was \(first); the insert pushes some lines off the screen)")
        check("document marked edited", doc.isDocumentEdited)
        doc.undoManager?.undo(); spin(0.1)
        check("undo restores the bytes", (try! doc.data(ofType: "Markdown and text")) == original)
        spin(Double(Settings.int("highlightDelayMs")) / 1000 + 0.3)
        let afterUndo = colouredPixels(parts.scroll)
        check("colours after undo", abs(afterUndo - first) <= first / 20, "(\(afterUndo) px, was \(first))")

        // (b) scroll within the coloured margin and back, then far away and back
        let height = parts.textView.frame.height
        if height > 4000 {
            scroll(parts, to: 1500); let near = colouredPixels(parts.scroll)
            scroll(parts, to: 0); let back = colouredPixels(parts.scroll)
            check("colours after scrolling a little and back", near > 0 && abs(back - first) <= first / 20, "(there \(near) px, back \(back) px, was \(first))")
            scroll(parts, to: height * 0.6); let far = colouredPixels(parts.scroll)
            check("colours far from the top", far > 0, "(\(far) px)")
            scroll(parts, to: 0); let home = colouredPixels(parts.scroll)
            check("colours back at the top", abs(home - first) <= first / 20, "(\(home) px, was \(first))")
        } else {
            print("skip scrolling checks: the document is only \(Int(height)) pt tall (use a larger file)")
        }
        check("still the same text engine", (parts.textView.textLayoutManager != nil ? 2 : 1) == engine)
        print(failures == 0 ? "SMOKE OK" : "SMOKE FAILED (\(failures))")
        exit(failures == 0 ? 0 : 1)
    }

    private static func saveLineEndings(in base: URL) -> Int {
        var failures = 0
        func check(_ description: String, _ ok: Bool) {
            print("\(ok ? "ok  " : "FAIL") \(description)")
            if !ok { failures += 1 }
        }
        func save(_ doc: EditorDocument, to url: URL) -> Data? {
            var result: Result<Data, Error>?
            spin(0.2)
            doc.save(to: url, ofType: "Markdown and text", for: .saveOperation) { error in
                result = Result { if let error { throw error }; return try Data(contentsOf: url) }
            }
            while result == nil { spin(0.05) }
            return try? result!.get()
        }
        let target = base.appendingPathComponent("marked.md")
        let link = base.appendingPathComponent("linked.md")
        let bom = Data([0xef, 0xbb, 0xbf])
        try! (bom + Data("first\n".utf8)).write(to: target)
        let fm = FileManager.default
        if (try? fm.destinationOfSymbolicLink(atPath: link.path)) == nil {
            try! fm.createSymbolicLink(atPath: link.path, withDestinationPath: target.lastPathComponent)
        }
        if let doc = open(link), let tv = doc.controller?.parts.textView, let url = doc.fileURL {
            check("opening a symlink opens its target", url == target.resolvingSymlinksInPath())
            check("BOM is hidden in the editor", tv.string == "first\n")
            tv.insertText("EDIT ", replacementRange: NSRange(location: 0, length: 0))
            check("saving through a symlink preserves the BOM in the target",
                  save(doc, to: url) == bom + Data("EDIT first\n".utf8) &&
                  (try? Data(contentsOf: target)) == bom + Data("EDIT first\n".utf8))
            check("the symlink still exists", (try? fm.destinationOfSymbolicLink(atPath: link.path)) == target.lastPathComponent)
            try! Data("reverted\n".utf8).write(to: target)
            doc.loadFromDisk(url)
            check("reverting to BOM-free UTF-8 leaves the next save BOM-free", save(doc, to: url) == Data("reverted\n".utf8))
            doc.close()
        } else {
            check("open document through a symlink", false)
        }

        for engine in [1, 2] {
            let url = base.appendingPathComponent("crlf-\(engine).md")
            let source = "A\r\nB\r\nC"
            try! Data(source.utf8).write(to: url)
            let old = Settings.store.volatileDomain(forName: UserDefaults.argumentDomain)
            var settings = old
            settings["textKit"] = engine
            Settings.store.setVolatileDomain(settings, forName: UserDefaults.argumentDomain)
            let opened = open(url)
            Settings.store.setVolatileDomain(old, forName: UserDefaults.argumentDomain)
            guard let doc = opened, let tv = doc.controller?.parts.textView else {
                check("open CRLF document in TextKit \(engine)", false)
                continue
            }
            tv.setSelectedRange(NSRange(location: 3, length: 0))
            tv.moveLeft(nil)
            tv.insertText("X", replacementRange: NSRange(location: NSNotFound, length: 0))
            check("TextKit \(engine): Left and type preserve both separators", save(doc, to: url) == Data("AX\r\nB\r\nC".utf8))
            tv.string = source
            tv.setSelectedRange(NSRange(location: 3, length: 0))
            tv.moveLeftAndModifySelection(nil)
            check("TextKit \(engine): Shift-Left selects the entire CRLF", tv.selectedRange() == NSRange(location: 1, length: 2))
            tv.deleteBackward(nil)
            check("TextKit \(engine): deleting the selection removes the entire CRLF", save(doc, to: url) == Data("AB\r\nC".utf8))
            tv.string = source
            tv.setSelectedRange(NSRange(location: 1, length: 0))
            tv.deleteForward(nil)
            check("TextKit \(engine): forward delete removes the entire CRLF", save(doc, to: url) == Data("AB\r\nC".utf8))
            check("editing kept TextKit \(engine)", (tv.textLayoutManager == nil ? 1 : 2) == engine)
            doc.close()
        }
        return failures
    }

    static func save(_ dir: String) {
        NSApplication.shared.setActivationPolicy(.prohibited)
        let base = URL(fileURLWithPath: dir)
        try? FileManager.default.createDirectory(at: base, withIntermediateDirectories: true)
        let utf8Text = "# Zażółć gęślą\n\nplain ünïcode text\n"
        // name, original bytes, expected bytes after inserting "EDIT " at the top
        let cases: [(String, Data, Data)] = [
            ("a.tex", utf8Text.data(using: .utf8)!, ("EDIT " + utf8Text).data(using: .utf8)!),
            ("b.hst", utf8Text.data(using: .utf8)!, ("EDIT " + utf8Text).data(using: .utf8)!),
            ("c_noext", utf8Text.data(using: .utf8)!, ("EDIT " + utf8Text).data(using: .utf8)!),
            ("e.yaml.bak", "key: value\n".data(using: .utf8)!, "EDIT key: value\n".data(using: .utf8)!),
        ]
        var failures = saveLineEndings(in: base)
        for (name, original, expected) in cases {
            let url = base.appendingPathComponent(name)
            try! original.write(to: url)
            guard let doc = open(url), let controller = doc.controller else { print("FAIL \(name): did not open"); failures += 1; continue }
            controller.parts.textView.insertText("EDIT ", replacementRange: NSRange(location: 0, length: 0))
            spin(0.2)
            var err: Error?
            var done = false
            doc.save(to: url, ofType: "Markdown and text", for: .saveOperation) { e in err = e; done = true }
            while !done { spin(0.05) }
            let onDisk = (try? Data(contentsOf: url)) ?? Data()
            let ok = err == nil && onDisk == expected
            print("\(ok ? "ok  " : "FAIL") save \(name) (\(doc.fileType ?? "no type"), \(doc.encoding == .utf8 ? "utf-8" : "latin-1")) \(err.map { "error: \($0)" } ?? "") edited-after-save: \(doc.isDocumentEdited)")
            if !ok { failures += 1 }
            doc.close()
        }
        // a file that is not UTF-8 (Latin-1, UTF-16 with its byte-order mark): shown read-only, never saved back in another encoding
        func readOnly(_ name: String, _ bytes: Data) {
            let url = base.appendingPathComponent(name)
            try! bytes.write(to: url)
            guard let doc = open(url), let controller = doc.controller else { print("FAIL \(name): did not open"); failures += 1; return }
            var err: Error?
            var done = false
            doc.save(to: url, ofType: "Markdown and text", for: .saveOperation) { e in err = e; done = true }
            while !done { spin(0.05) }
            let saveItem = NSMenuItem(title: "Save", action: #selector(NSDocument.save(_:)), keyEquivalent: "s")
            let ok = doc.notUTF8 && !controller.parts.textView.isEditable && err != nil && (try? Data(contentsOf: url)) == bytes
                && !doc.validateUserInterfaceItem(saveItem) && controller.statusBar.encodingName.hasSuffix("read-only")
            print("\(ok ? "ok  " : "FAIL") \(name): not UTF-8, read-only, the save refused and the bytes kept \(ok ? "" : "notUTF8 \(doc.notUTF8) editable \(controller.parts.textView.isEditable) error \(err.map { "\($0)" } ?? "none")")")
            if !ok { failures += 1 }
            doc.close()
        }
        readOnly("d.md", "café ünï\n".data(using: .isoLatin1)!)
        readOnly("u16.txt", Data([0xFF, 0xFE]) + "UTF-16 text\n".data(using: .utf16LittleEndian)!)
        // a reload that fails (the file can no longer be read) says why and leaves the window as it was
        let locked = base.appendingPathComponent("locked.md")
        try! "kept\n".write(to: locked, atomically: true, encoding: .utf8)
        if let doc = open(locked), let controller = doc.controller {
            controller.parts.textView.insertText("EDIT ", replacementRange: NSRange(location: 0, length: 0))
            spin(0.2)   // let the undo group close, so the window counts as edited
            chmod(locked.path, 0)
            EditorDocument.quietErrors = true
            doc.loadFromDisk(locked)
            EditorDocument.quietErrors = false
            chmod(locked.path, 0o644)
            let ok = doc.lastReloadError != nil && controller.currentString() == "EDIT kept\n" && doc.isDocumentEdited
            print("\(ok ? "ok  " : "FAIL") a reload that fails is reported and leaves the text \(ok ? "" : "error \(doc.lastReloadError.map { "\($0)" } ?? "none")")")
            if !ok { failures += 1 }
            doc.updateChangeCount(.changeCleared)
            doc.close()
        }
        // a file that another program rewrites while it is open: an unedited window follows it, an edited one keeps its lines and shows the others (`--smoke-outside` has the rest)
        let outside = base.appendingPathComponent("outside.md")
        try! "one\n".write(to: outside, atomically: true, encoding: .utf8)
        if let doc = open(outside), let controller = doc.controller {
            func rewrite(_ text: String) {
                let p = Process(); p.executableURL = URL(fileURLWithPath: "/bin/sh"); p.arguments = ["-c", "sleep 1.1; printf '%s' \"$2\" > \"$1\"", "sh", outside.path, text]
                try? p.run(); p.waitUntilExit()
            }
            func wait(_ want: String) -> Bool { for _ in 0..<60 { spin(0.1); if controller.currentString() == want { return true } }; return false }
            func report(_ name: String, _ ok: Bool, _ got: String) { print("\(ok ? "ok  " : "FAIL") \(name) \(ok ? "" : got)"); if !ok { failures += 1 } }
            rewrite("two\n")
            report("an unedited window follows a file another program rewrote", wait("two\n"), controller.currentString().debugDescription)
            controller.parts.textView.insertText("MINE ", replacementRange: NSRange(location: 0, length: 0))
            spin(0.2)
            rewrite("three\n")
            for _ in 0..<40 where controller.outside.both == 0 { spin(0.1) }
            report("an edited window keeps its line and has the other one beside it", controller.currentString() == "MINE two\n" && doc.isDocumentEdited && controller.outside.places.map(\.theirs) == [["three"]], controller.currentString().debugDescription)
            controller.outside.places.first.map { controller.outside.putOther($0.id) }
            report("... which takes its place with Use This", controller.currentString() == "three\n" && controller.outside.places.isEmpty, controller.currentString().debugDescription)
            rewrite("four\n")
            report("... and the next change is taken again, the window is unedited", wait("four\n") && !doc.isDocumentEdited, controller.currentString().debugDescription)
            controller.parts.textView.insertText("X", replacementRange: NSRange(location: 0, length: 0))
            spin(0.2)   // let the undo group close before checking for unautosaved changes
            var autosaveDone = false
            var autosaveError: Error?
            doc.autosave(withImplicitCancellability: false) { error in
                autosaveError = error
                controller.parts.textView.insertText("Y", replacementRange: NSRange(location: 0, length: 0))
                autosaveDone = true
            }
            while !autosaveDone { spin(0.05) }
            let saved = Data("Xfour\n".utf8)
            spin(1.0)
            report("typing after the in-place autosave survives the watcher",
                   autosaveError == nil && (try? Data(contentsOf: outside)) == saved
                       && controller.currentString() == "YXfour\n" && doc.isDocumentEdited,
                   autosaveError.map { "\($0)" } ?? controller.currentString().debugDescription)
            try! FileManager.default.setAttributes([.modificationDate: Date(timeIntervalSinceNow: -5)], ofItemAtPath: outside.path)
            spin(1.0)
            report("touching the file leaves both the saved bytes and the edits",
                   (try? Data(contentsOf: outside)) == saved && controller.currentString() == "YXfour\n" && doc.isDocumentEdited,
                   controller.currentString().debugDescription)
            doc.updateChangeCount(.changeCleared)
            doc.close()
        }
        // with reloadOnDiskChange off, a coordinated write by "another program" leaves the window alone: NSDocument's own revert is not called
        // (it reverted an unedited document by itself, against the setting, and raced the watcher's reload when the setting is on)
        let still = base.appendingPathComponent("still.md")
        try! "first\n".write(to: still, atomically: true, encoding: .utf8)
        var arguments = Settings.store.volatileDomain(forName: UserDefaults.argumentDomain)
        let before = arguments["reloadOnDiskChange"]
        arguments["reloadOnDiskChange"] = 0
        Settings.store.setVolatileDomain(arguments, forName: UserDefaults.argumentDomain)
        if let doc = open(still), let controller = doc.controller {
            spin(0.5)
            var error: NSError?
            NSFileCoordinator(filePresenter: nil).coordinate(writingItemAt: still, options: .forReplacing, error: &error) { url in
                try? "second\n".write(to: url, atomically: false, encoding: .utf8)
            }
            spin(2.5)
            let ok = controller.currentString() == "first\n" && (try? String(contentsOf: still, encoding: .utf8)) == "second\n"
            print("\(ok ? "ok  " : "FAIL") reloadOnDiskChange 0: the window keeps its text when the file is rewritten \(ok ? "" : controller.currentString().debugDescription)")
            if !ok { failures += 1 }
            // View > Reload reads it all the same; changes in the window stay, with the file's beside them where both changed a line
            controller.reloadFile(nil)
            let read = controller.currentString() == "second\n" && !doc.isDocumentEdited
            controller.parts.textView.insertText("mine ", replacementRange: NSRange(location: 0, length: 0))
            spin(0.3)
            controller.reloadFile(nil)
            let same = controller.currentString() == "mine second\n"            // the file is the one that was read: nothing to ask
            try? "third\n".write(to: still, atomically: false, encoding: .utf8)
            controller.reloadFile(nil)
            let kept = controller.currentString() == "mine second\n" && doc.isDocumentEdited && controller.outside.both == 1
            controller.outside.places.first.map { controller.outside.putOther($0.id) }
            let loaded = controller.currentString() == "third\n"
            print("\(read && same && kept && loaded ? "ok  " : "FAIL") View > Reload reads the file and keeps the window's changes \(read) \(same) \(kept) \(loaded)")
            doc.updateChangeCount(.changeCleared)
            if !(read && same && kept && loaded) { failures += 1 }
            doc.close()
        }
        arguments["reloadOnDiskChange"] = before
        Settings.store.setVolatileDomain(arguments, forName: UserDefaults.argumentDomain)
        print(failures == 0 ? "SAVE OK" : "SAVE FAILED (\(failures))")
        exit(failures == 0 ? 0 : 1)
    }
}

/// `pdfmdedit --smoke-prefs FILE`: builds the Settings window WITHOUT showing it (asserted), changes every kind of control
/// through its action like a click would, and checks what was stored and what the open editor window did with it. It uses a
/// scratch settings domain, never the app's real one, which is removed at the end.
enum PrefsSmoke {
    static func run(_ path: String) {
        NSApplication.shared.setActivationPolicy(.prohibited)
        Palette.reload()

        guard let doc = Smoke.open(URL(fileURLWithPath: path)), let editor = doc.controller else { print("FAIL open"); exit(1) }
        let tv = editor.parts.textView
        let prefs = PreferencesController()
        var failures = 0
        func check(_ name: String, _ ok: Bool, _ detail: String = "") {
            print("\(ok ? "ok  " : "FAIL") \(name) \(detail)")
            if !ok { failures += 1 }
        }
        func control(_ key: String) -> NSControl { prefs.controls[key]! }
        func fire(_ c: NSControl) { _ = c.sendAction(c.action, to: c.target) }
        func stored(_ key: String) -> Any? { Settings.store.object(forKey: key) }
        func choose(_ key: String, title: String) { let p = control(key) as! NSPopUpButton; p.selectItem(withTitle: title); fire(p) }

        check("settings window not shown", prefs.window?.isVisible == false)
        check("controls generated from the tables", prefs.controls.count >= Settings.items.count + Settings.texts.count + Palette.roles.count * 4 + Palette.marks.count * 3 + PreferencesController.tabs.count,
              "(\(prefs.controls.count) controls)")
        let pages = PreferencesController.tabs
        check("every setting is on a page of the list, and every page holds something", Set(Settings.items.map(\.tab) + Settings.texts.map(\.tab)) == Set(pages) && prefs.pages.allSatisfy { !$0.groups.isEmpty })

        // the words: no row speaks in the command line's numbers, every menu has a name for each value, and no word is left of a setting that is gone
        let known = Set(Settings.items.map(\.key) + Settings.texts.map(\.key))
        let sentences = Settings.items.map { ($0.key, SettingsWords.sentence($0.key, $0.help)) } + Settings.texts.map { ($0.key, SettingsWords.sentence($0.key, $0.help)) }
        let numeric = sentences.filter { $0.1.range(of: "[0-9a-z] = ", options: .regularExpression) != nil }.map(\.0)
        check("no sentence speaks in the command line's numbers", numeric.isEmpty, numeric.joined(separator: ", "))
        let unnamed = Settings.items.filter { if case .choice(let v) = $0.kind { return SettingsWords.names[$0.key]?.count != v.count }; return false }.map(\.key)
        check("every menu has a name for each value", unnamed.isEmpty, unnamed.joined(separator: ", "))
        let stale = (Array(SettingsWords.said.keys) + SettingsWords.names.keys + SettingsWords.labels.keys + SettingsWords.options.keys + SettingsWords.groups.values.flatMap { $0.flatMap(\.keys) } + SettingsWords.everyday + SettingsWords.rare).filter { !known.contains($0) }
        check("no words for a setting that is gone", stale.isEmpty, stale.joined(separator: ", "))
        check("every role of the colouring has a name", Palette.roles.allSatisfy { SettingsWords.roles[$0.key] != nil }, Palette.roles.filter { SettingsWords.roles[$0.key] == nil }.map(\.key).joined(separator: ", "))

        // the window stays as it is on every page, nothing is wider than it, and Advanced moves nothing above it
        func visible(_ key: String) -> Bool { !control(key).isHiddenOrHasHiddenAncestor }
        func place(_ key: String) -> NSRect { prefs.scroll.documentView!.layoutSubtreeIfNeeded(); return control(key).convert(control(key).bounds, to: prefs.scroll.documentView) }
        let frame = prefs.window!.frame
        var moved: [String] = [], wide: [String] = []
        for id in pages {
            prefs.select(tab: id); prefs.window!.layoutIfNeeded()
            if prefs.window!.frame != frame { moved.append(id) }
            for p in prefs.pages where !p.isHidden { if p.id != id { moved.append("\(p.id) beside \(id)") }; if p.fittingSize.width > PreferencesController.rowWidth + 0.5 { wide.append("\(id) \(p.fittingSize.width)") } }
        }
        check("the window keeps its size on every page, and shows one", moved.isEmpty, moved.joined(separator: ", "))
        check("no page is wider than the window", wide.isEmpty, wide.joined(separator: ", "))
        prefs.window!.layoutIfNeeded()
        let titles = pages.indices.compactMap { prefs.list.view(atColumn: 0, row: $0, makeIfNecessary: true) as? NSTableCellView }
        titles.forEach { $0.layoutSubtreeIfNeeded() }
        check("the list names every page, in full", titles.count == pages.count && titles.allSatisfy { $0.textField!.frame.width >= $0.textField!.intrinsicContentSize.width && !$0.textField!.stringValue.isEmpty },
              titles.map { "\($0.textField!.stringValue) \(Int($0.textField!.frame.width))/\(Int($0.textField!.intrinsicContentSize.width))" }.joined(separator: ", "))
        prefs.select(tab: "Editor")
        let editorPage = prefs.pages.first { $0.id == "Editor" }!, before = place("wrapLines")
        check("numbers wait behind Advanced, the size of the text does not", visible("fontSize") && visible("wrapLines") && !visible("lineNumberPadding"))
        editorPage.advanced.performClick(nil)
        check("Advanced opens them and moves nothing above", visible("lineNumberPadding") && place("wrapLines") == before)
        editorPage.advanced.performClick(nil)
        check("and closes again", !visible("lineNumberPadding"))

        // the search: over all pages, Advanced or not, by the name, the sentence or the key
        func look(_ s: String) { prefs.search.stringValue = s; prefs.controlTextDidChange(Notification(name: NSControl.textDidChangeNotification, object: prefs.search)) }
        look("zoom")
        check("a search finds on every page, behind Advanced too", visible("pdfZoomMaxPercent") && visible("htmlZoomStepPercent") && visible("pdfOpenFit") && !visible("wrapLines") && prefs.nothing.isHidden && prefs.list.selectedRow == -1)
        look("  Wrap LONG ")
        check("in any case, all of its words", visible("wrapLines") && !visible("fontSize") && prefs.pages.filter { !$0.isHidden }.count == 1)
        look("lineNumberPadding"); check("by the key of the command line", visible("lineNumberPadding"))
        look("italic"); check("the colours and the shortcuts as well", visible("color.italic.light") && visible("shortcut.format.italic"))
        look("qqzz"); check("a search that finds nothing says so", !prefs.nothing.isHidden && prefs.nothing.stringValue.contains("qqzz") && prefs.pages.allSatisfy(\.isHidden))
        look(""); check("without a search the page is back", visible("wrapLines") && !visible("lineNumberPadding") && prefs.nothing.isHidden && prefs.list.selectedRow == pages.firstIndex(of: "Editor"))
        look("zoom"); prefs.select(tab: "PDF"); check("a page chosen ends the search", prefs.search.stringValue.isEmpty && visible("pdfDisplayMode") && !visible("pdfZoomMaxPercent"))
        prefs.select(tab: "Colours")
        let well = place("color.heading.light"), marks = place("color.lineNumbers.dark")
        (control("color.lineNumbers.light") as! NSColorWell).color = .red; fire(control("color.lineNumbers.light"))
        check("the line numbers have a colour here", (stored("color.lineNumbers") as? String ?? "").hasPrefix("#") && Palette.lineNumbers != nil && visible("reset.lineNumbers"))
        check("Reset appears and moves nothing", place("color.heading.light") == well && place("color.lineNumbers.dark") == marks && !visible("reset.heading"))
        fire(control("reset.lineNumbers")); check("and takes it back", stored("color.lineNumbers") == nil && !visible("reset.lineNumbers"))
        prefs.select(tab: "General")

        // a flag: wrap lines
        let wrap = control("wrapLines") as! NSSwitch
        wrap.state = .off; fire(wrap)
        check("flag stored", (stored("wrapLines") as? NSNumber)?.intValue == 0)
        check("flag applied to the open window", tv.textContainer?.widthTracksTextView == false)
        wrap.state = .on; fire(wrap)
        check("flag back on", tv.textContainer?.widthTracksTextView == true)

        // a number: the font size
        let size = control("fontSize") as! NSTextField
        size.stringValue = "19"; fire(size)
        check("number stored", (stored("fontSize") as? NSNumber)?.doubleValue == 19)
        check("font size applied to the open window", tv.font?.pointSize == 19, "(\(tv.font?.pointSize ?? 0))")
        var validationMessages: [String] = []
        prefs.validationAlert = { validationMessages.append($0) }
        size.stringValue = "not a number"; fire(size)
        let expectedError = Settings.numericError("fontSize", .nan)
        check("a wrong entry reports its validation error", expectedError.map { validationMessages == [$0] } == true,
              validationMessages.joined(separator: "; "))
        check("a wrong entry is refused and shown as it was", size.stringValue == "19" && (stored("fontSize") as? NSNumber)?.doubleValue == 19)
        check("validation shows no window", !NSApplication.shared.windows.contains(where: \.isVisible))

        // popups: the font, the theme, the text engine
        choose("fontName", title: "Menlo")
        check("font stored and applied", stored("fontName") as? String == "Menlo" && tv.font?.familyName == "Menlo", "(\(tv.font?.familyName ?? "?"))")
        choose("themeDark", title: "Lakritz")
        check("dark theme stored and loaded", stored("themeDark") as? String == "Lakritz" && Palette.darkTheme?.name == "Lakritz")
        let bg = Palette.resolved("heading", dark: true)
        check("a role takes the new theme's colour", Palette.hex(bg) == Palette.hex(Palette.darkTheme!.categories["types"]!), "(\(Palette.hex(bg)))")
        let engine = tv.textLayoutManager != nil ? 2 : 1
        choose("textKit", title: "Older")
        check("text engine stored, the open window keeps its engine", (stored("textKit") as? NSNumber)?.intValue == 1 && (tv.textLayoutManager != nil ? 2 : 1) == engine)

        // a role's colour, its category, its reset
        let red = control("color.heading.light") as! NSColorWell
        red.color = NSColor(srgbRed: 1, green: 0, blue: 0, alpha: 1); fire(red)
        let spec = stored("color.heading") as? String ?? ""
        check("colour stored as light,dark", spec.hasPrefix("#FF0000,#"), "(\(spec))")
        check("colour applied", Palette.hex(Palette.resolved("heading", dark: false)) == "#FF0000")
        choose("category.math", title: "plain text")
        check("category `text` stored and the role follows the plain text", stored("category.math") as? String == "text"
              && Palette.hex(Palette.resolved("math", dark: true)) == Palette.hex(Palette.darkTheme!.text))
        fire(control("reset.heading"))
        check("reset removes the colour", stored("color.heading") == nil)

        // restore defaults per tab
        fire(control("restore.Editor"))
        check("restore defaults on the Editor tab", stored("fontSize") == nil && stored("fontName") == nil && tv.font?.pointSize == 13 && size.stringValue == "13", "(font \(tv.font?.fontName ?? "?") \(tv.font?.pointSize ?? 0))")
        fire(control("restore.Colours"))
        check("restore defaults on the Colours tab", stored("themeDark") == nil && stored("category.math") == nil && Palette.darkTheme?.name == "Anura (Dark)")

        // what the window really draws, once, to be sure it is not empty
        if let content = prefs.window?.contentView, let rep = content.bitmapImageRepForCachingDisplay(in: content.bounds) {
            content.cacheDisplay(in: content.bounds, to: rep)
            check("the window renders", rep.pixelsWide > 100 && rep.pixelsHigh > 100, "(\(rep.pixelsWide)x\(rep.pixelsHigh) px)")
        }
        // the status bar: counts worked out independently from the file's own bytes
        let data = try! Data(contentsOf: URL(fileURLWithPath: path))
        let source = String(decoding: data, as: UTF8.self)
        let stats = editor.stats!, bar = editor.statusBar!
        func settle(_ done: () -> Bool) { let t = Bench.now(); while !done() && Bench.ms(since: t) < 20000 { Smoke.spin(0.02) } }
        settle { stats.lines != nil && stats.caretLine != nil }
        let expectLines = source.utf8.reduce(1) { $0 + ($1 == 10 ? 1 : 0) }
        check("status: lines counted", stats.lines == expectLines, "(\(stats.lines.map(String.init) ?? "nil") of \(expectLines))")
        check("status: characters are UTF-16 units", stats.length == source.utf16.count)
        check("status: words and characters as one sees them", stats.whole?.characters == source.count && stats.whole?.words == source.split(whereSeparator: \.isWhitespace).filter { $0.contains { $0.isLetter || $0.isNumber } }.count, "\(String(describing: stats.whole)) of \(source.count)")
        check("status: caret at the top is line 1, location 0", stats.caretLine == 1 && stats.location == 0)
        check("status text", bar.texts.left.hasPrefix("Lines:") && bar.texts.right.contains("UTF-8") && bar.texts.right.contains("LF"), "(\(bar.texts.left) | \(bar.texts.right))")
        tv.textStorage?.replaceCharacters(in: NSRange(location: 0, length: 0), with: "x\ny\n")
        settle { stats.lines == expectLines + 2 }
        check("status: an edit at the top is counted", stats.lines == expectLines + 2, "(\(stats.lines.map(String.init) ?? "nil"))")
        tv.setSelectedRange(NSRange(location: (tv.string as NSString).length, length: 0))
        settle { stats.caretLine == expectLines + 2 }
        check("status: caret at the end is on the last line", stats.caretLine == expectLines + 2, "(\(stats.caretLine.map(String.init) ?? "nil"))")
        tv.setSelectedRange(NSRange(location: 2, length: 0))
        settle { stats.caretLine == 2 }
        check("status: caret moved back counts backwards", stats.caretLine == 2, "(\(stats.caretLine.map(String.init) ?? "nil"))")
        tv.textStorage?.replaceCharacters(in: NSRange(location: 0, length: 2), with: "")   // an edit before the anchor
        settle { stats.lines == expectLines + 1 && stats.caretLine == 1 }
        check("status: an edit before the caret recounts", stats.lines == expectLines + 1 && stats.caretLine == 1, "(\(stats.lines.map(String.init) ?? "nil"), line \(stats.caretLine.map(String.init) ?? "nil"))")
        Settings.set("statusBar", 0)
        check("status bar hidden by its setting", bar.isHidden && editor.content.editor.frame.height == editor.content.bounds.height)
        Settings.set("statusBar", 1)
        check("status bar back", !bar.isHidden && bar.frame.height == StatusBar.height && editor.content.editor.frame.minY == StatusBar.height)
        Settings.set("statusLines", 0); Settings.set("statusEncoding", 0)
        check("status elements switch off one by one", !bar.texts.left.contains("Lines:") && !bar.texts.right.contains("UTF-8") && bar.texts.left.contains("Characters:"))
        Settings.remove(["statusLines", "statusEncoding"])
        let room = bar.frame
        var cut: [String] = [], narrower = Int.max
        for width in stride(from: 900.0, through: 60, by: -40) {
            bar.setFrameSize(NSSize(width: width, height: room.height)); bar.needsLayout = true; bar.layoutSubtreeIfNeeded()
            let items = (bar.shown.left + "   " + bar.shown.right).components(separatedBy: "   ").filter { !$0.isEmpty }
            if width == 900, bar.shown != bar.texts { cut.append("not all at 900: \(bar.shown)") }
            if items.count > narrower { cut.append("more at \(width)") }
            narrower = items.count
            let whole = (bar.texts.left + "   " + bar.texts.right).components(separatedBy: "   ")
            if let part = items.first(where: { !whole.contains($0) }) { cut.append("\(part) at \(width)") }
        }
        check("a narrow status bar leaves items out, whole ones", cut.isEmpty && narrower <= 1, "\(cut)")
        bar.setFrameSize(room.size); bar.needsLayout = true
        check("two spaces stay two spaces", !NSSpellChecker.isAutomaticPeriodSubstitutionEnabled)          // what macOS would do, not what was set

        // the line numbers: the margin's rows, worked out independently from the text, on both text engines
        func rulerChecks(_ engine: Int) {
            let parts = makeEditor(frame: NSRect(x: 0, y: 0, width: 900, height: 700), highlight: false, textKit2: engine == 2)
            let own = parts.textView
            own.string = source
            let st = TextStats(own)
            let ruler = LineNumberRuler(scroll: parts.scroll, textView: own, stats: st)
            parts.scroll.verticalRulerView = ruler
            parts.scroll.hasVerticalRuler = true
            parts.scroll.rulersVisible = true
            parts.scroll.layoutSubtreeIfNeeded()
            Smoke.spin(0.1)
            let units = Array(source.utf16)
            let name = "line numbers (TextKit \(engine))"
            let top = ruler.visibleRows()
            check("\(name): the first row is line 1 at the top", top.first?.line == 1 && top.first?.location == 0 && top.count > 5, "(\(top.count) rows)")
            check("\(name): the margin has a width", ruler.ruleThickness > 10, "(\(Int(ruler.ruleThickness)) pt)")
            func consistent(_ rows: [LineNumberRuler.Row]) -> Bool {
                guard let first = rows.first else { return false }
                var expect = 1 + units[..<first.location].reduce(0) { $0 + ($1 == 10 ? 1 : 0) }
                if first.line != expect { return false }
                for (a, b) in zip(rows, rows.dropFirst()) {
                    expect += units[a.location..<b.location].reduce(0) { $0 + ($1 == 10 ? 1 : 0) }
                    if b.line != expect || b.baseline <= a.baseline { return false }
                }
                return true
            }
            check("\(name): consecutive rows are consecutive lines, top to bottom", consistent(top))
            let middle = units.count / 2
            own.scrollRangeToVisible(NSRange(location: middle, length: 0))
            Smoke.spin(0.2)
            let mid = ruler.visibleRows()
            check("\(name): after a jump to the middle every number is the true line", consistent(mid) && (mid.first?.location ?? 0) > 0, "(first row line \(mid.first?.line ?? 0))")
            own.setSelectedRange(NSRange(location: middle, length: 0))
            own.textStorage?.replaceCharacters(in: NSRange(location: 0, length: 0), with: "x\ny\nz\n")   // an edit above the screen
            Smoke.spin(0.2)
            let units2 = Array((own.string as String).utf16)
            let after = ruler.visibleRows()
            var truth = 1
            if let f = after.first { truth += units2[..<f.location].reduce(0) { $0 + ($1 == 10 ? 1 : 0) } }
            check("\(name): an edit above the screen renumbers", after.first?.line == truth, "(\(after.first?.line ?? 0) of \(truth))")
            own.string = "a\nb\n"
            parts.scroll.contentView.scroll(to: .zero)   // nothing displays here, so the old scroll position would stay
            parts.scroll.reflectScrolledClipView(parts.scroll.contentView)
            Smoke.spin(0.1)
            let tiny = ruler.visibleRows()
            check("\(name): a text ending in a line break has its empty last line numbered", tiny.map(\.line) == [1, 2, 3], "(\(tiny.map(\.line)))")
            let gaps = zip(tiny, tiny.dropFirst()).map { $1.baseline - $0.baseline }
            check("\(name): the empty last line sits one line below the one above it", gaps.count == 2 && abs(gaps[0] - gaps[1]) < 1.5, "(gaps \(gaps))")
            own.string = "a\r\nb\rc\nd"
            Smoke.spin(0.1)
            let mixed = ruler.visibleRows().map(\.line)
            check("\(name): CRLF and stray CR each advance the ruler once", mixed == [1, 2, 3, 4], "(\(mixed))")
            own.string = ""
            Smoke.spin(0.1)
            check("\(name): an empty text has line 1", ruler.visibleRows().map(\.line) == [1], "(\(ruler.visibleRows().map(\.line)))")
        }
        rulerChecks(2)
        rulerChecks(1)
        let rulerOn = editor.parts.scroll.rulersVisible
        Settings.set("lineNumbers", 0)
        check("line numbers hidden by their setting, shown by default", rulerOn && !editor.parts.scroll.rulersVisible)
        Settings.set("lineNumbers", 1)
        check("line numbers back", editor.parts.scroll.rulersVisible)

        // `--png DIR`: a picture of every page, of an open Advanced and of a search, in both appearances (drawn into a bitmap, never shown)
        if let i = CommandLine.arguments.firstIndex(of: "--png"), i + 1 < CommandLine.arguments.count, let view = prefs.window?.contentView {
            let dir = URL(fileURLWithPath: CommandLine.arguments[i + 1])
            try? FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)
            for look_ in [NSAppearance.Name.aqua, .darkAqua] {
                prefs.window?.appearance = NSAppearance(named: look_)
                func shot(_ name: String) { SidebarSmoke.picture(view, dir.appendingPathComponent("\(look_ == .aqua ? "light" : "dark")-\(name).png").path) }
                for id in pages { prefs.select(tab: id); shot(id) }
                prefs.select(tab: "Editor"); editorPage.open = true; prefs.scroll.documentView?.layoutSubtreeIfNeeded()
                prefs.scroll.contentView.scroll(to: NSPoint(x: 0, y: 560)); shot("Editor-advanced"); editorPage.open = false
                look("zoom"); shot("search"); look("qqzz"); shot("search-none"); look("")
            }
        }
        check("settings window still not shown", prefs.window?.isVisible == false)
        print(failures == 0 ? "PREFS OK" : "PREFS FAILED (\(failures))")
        exit(failures == 0 ? 0 : 1)
    }
}
