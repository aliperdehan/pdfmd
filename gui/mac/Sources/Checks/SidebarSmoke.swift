import Cocoa

/// `pdfmdedit --smoke-sidebar CASES [--png DIR]`: the outline against the cases all clients share (tests/fixtures/outline-cases.json), then the sidebar of an editor
/// window (never shown) against a real `pdfmd --serve`: what is listed, how it follows the folder, the text and the caret, what a click opens, that the windows of
/// one folder share one server, that it ends with the last of them, and what is said without pdfmd.
enum SidebarSmoke {
    static func run(_ cases: String) {
        NSApplication.shared.setActivationPolicy(.prohibited)
        var failures = 0
        func check(_ name: String, _ ok: Bool, _ detail: String = "") {
            print("\(ok ? "ok  " : "FAIL") \(name) \(detail)")
            if !ok { failures += 1 }
        }
        func wait(_ t: Double, _ cond: () -> Bool) -> Bool { PDFSmoke.wait(t, cond) }

        // the outline
        let list = (try? JSONSerialization.jsonObject(with: Data(contentsOf: URL(fileURLWithPath: cases)))) as? [[String: Any]] ?? []
        var wrong: [String] = []
        for c in list {
            let text = c["text"] as! String, found = Outline.headings(text)
            let same = found.map { "\($0.level) \($0.title) \($0.line)" } == (c["headings"] as! [[Any]]).map { "\($0[0]) \($0[1]) \($0[2])" }
            let starts = found.allSatisfy { h in (text as NSString).substring(from: h.location).drop { $0 == " " }.hasPrefix("#") }
            if !same || !starts { wrong.append("\(c["why"]!): \(found.map { "\($0.level) \($0.title) \($0.line)" })") }
        }
        check("the outline of the \(list.count) shared cases", !list.isEmpty && wrong.isEmpty, wrong.first ?? "")
        let big = String(repeating: "## A heading\n\nSome text, some more text and `code`.\n\n", count: 180_000)
        let t0 = Bench.now(), many = Outline.headings(big).count, ms = Bench.ms(since: t0)
        check("a text of \(big.utf8.count / 1_000_000) MB is read quickly", many == 180_000 && ms < 5000, String(format: "%.0f ms", ms))

        // the pdfmd of the checkout the cases lie in, else the one that is found
        let checkout = URL(fileURLWithPath: cases).standardizedFileURL.deletingLastPathComponent().deletingLastPathComponent().deletingLastPathComponent().appendingPathComponent("scripts/pdfmd")
        let own: String? = FileManager.default.fileExists(atPath: checkout.path) ? "python3 '\(checkout.path)'" : nil
        FolderServer.commandOverride = own

        // a folder with parts, pictures, a script, a program and a folder that nothing needs
        let fm = FileManager.default, dir = URL(fileURLWithPath: NSTemporaryDirectory()).appendingPathComponent("colophon smoke sidebar \(getpid())")
        try! fm.createDirectory(at: dir.appendingPathComponent("parts"), withIntermediateDirectories: true)
        try! fm.createDirectory(at: dir.appendingPathComponent("figures"), withIntermediateDirectories: true)
        defer { try? fm.removeItem(at: dir) }
        func write(_ name: String, _ text: String) { try! text.write(to: dir.appendingPathComponent(name), atomically: true, encoding: .utf8) }
        write("report.md", "---\ntitle: T\nparts: auto\n# not a heading\n---\n\n# Intro\n\ntext\n\n## Aim\n\nmore\n\n# End\n")
        write("parts/01-one.md", "# One\n"); write("parts/10-ten.md", "# Ten\n"); write("parts/2-two.md", "# Two\n")
        write("refs.bib", ""); write("data.csv", "a,b\n"); write("run.command", "#!/bin/sh\necho hi\n"); write("setup.yaml", "# a comment\na: 1\n")
        try! Data([0xcf, 0xfa, 0xed, 0xfe, 0, 0, 0, 0]).write(to: dir.appendingPathComponent("program"))
        try! Data([0x89, 0x50, 0x4e, 0x47, 0, 0]).write(to: dir.appendingPathComponent("figures/a.png"))
        try! Data([0x50, 0x4b, 3, 4, 0, 0]).write(to: dir.appendingPathComponent("letter.docx"))
        for (name, way) in [("report.md", SidebarController.Way.here), ("run.command", .here), ("program", .finder), ("figures/a.png", .otherApp), ("letter.docx", .otherApp), ("refs.bib", .here)] {
            check("a click on \(name) opens it \(way)", SidebarController.way(for: dir.appendingPathComponent(name)) == way, "\(SidebarController.way(for: dir.appendingPathComponent(name)))")
        }

        guard let doc = Smoke.open(dir.appendingPathComponent("report.md")), let c = doc.controller else { print("FAIL open"); exit(1) }
        let side = c.sidebar, tv = c.parts.textView
        check("a new window has no sidebar, and nothing was started", !c.split.sidebarShown && !side.isActive && FolderServer.running == 0 && c.bar.sideItem?.label == "Show Sidebar")
        // opened as a person opens it: it slides out of nothing, and what is put in then must grow with it
        let before = c.window!.frame
        c.split.setSidebar(true, animated: true)
        func fills() -> Bool { side.view.subviews.first.map { $0.frame == side.view.bounds && $0.frame.width > 150 && $0.frame.height > 300 } ?? false }
        check("sliding open: the lists fill the sidebar", wait(5) { c.window!.layoutIfNeeded(); return fills() }, "\(side.view.subviews.first?.frame ?? .zero) in \(side.view.bounds)")
        check("... and the window keeps its size", c.window!.frame == before, "\(before) \(c.window!.frame)")
        func share(_ side: SidebarController) -> Int { guard let panes = side.view.subviews.first as? NSSplitView, panes.frame.height > 0 else { return -1 }; return Int((100 * panes.arrangedSubviews[0].frame.height / panes.frame.height).rounded()) }
        check("... the files have their half of it", abs(share(side) - 50) <= 1, "\(share(side)) %")
        c.split.setSidebar(false, animated: true)
        check("sliding shut: nothing goes on", wait(5) { !side.isActive && FolderServer.running == 0 } && !c.split.sidebarShown)
        PDFSmoke.wait(0.5) { false }
        let full = c.content.frame.width, started = Bench.now()
        c.bar.pressSidebar(nil)
        check("the button shows it, the window keeps its size", c.split.sidebarShown && side.isActive && c.bar.sideItem?.label == "Hide Sidebar" && Settings.flag("sidebarShown"))
        c.window!.layoutIfNeeded()
        check("opening it leaves the setting alone", Settings.number("sidebarWidth") == 220, "\(Settings.number("sidebarWidth"))")
        check("it has the width of the setting", abs(c.split.sidebarWidth - 220) < 2 && c.content.frame.width <= full - 220, "\(c.split.sidebarWidth), text \(c.content.frame.width) of \(full)")
        check("a text with headings is not said to have none", side.bare.isHidden)
        check("the outline is there at once", wait(5) { side.outline.numberOfRows == 3 }, "\(side.headings.map(\.title))")
        func names() -> [String] { (0..<side.files.numberOfRows).compactMap { (side.files.item(atRow: $0) as? SidebarController.Node)?.path } }
        let listed = wait(30) { side.server?.state == .ready }
        print(String(format: "   the files %.0f ms after the button (pdfmd looked for as well)", Bench.ms(since: started)))
        check("pdfmd lists the folder", listed, "\(String(describing: side.server?.state)) \(side.note.stringValue)")
        guard listed else { print("SIDEBAR SMOKE FAILED"); exit(1) }
        check("folders first and closed, then the files", names() == ["figures", "parts", "data.csv", "letter.docx", "program", "refs.bib", "report.md", "run.command", "setup.yaml"], "\(names())")
        check("the open file is marked, and the document's main file named", side.files.selectedRow == names().firstIndex(of: "report.md") && side.server?.project.main == "report.md")
        check("nothing is said when all is well", side.note.isHidden && side.again.isHidden, side.note.stringValue)

        // the icons of the files: the four looks
        func icon(_ path: String) -> (image: NSImage?, tint: NSColor?) {
            guard let row = names().firstIndex(of: path), let cell = side.files.view(atColumn: 0, row: row, makeIfNecessary: true) as? SidebarCell else { return (nil, nil) }
            return (cell.imageView?.image, cell.tint)
        }
        let usual = Settings.string("fileIcons")
        for (name, type) in [("a.MD", "md"), ("x/b.markdown", "md"), ("r.20261226-184135.md.bak", "bak"), (".kit", "kit"), ("t.html5", "template"), ("p.ltx", "tex"), ("s.yml", "yaml"), ("f.svg", "svg"), ("a.png", nil), ("Makefile", nil), ("d.md/x", nil)] as [(String, String?)] {
            check("the type of \(name) is \(type ?? "none of the table's")", FileIcons.type(of: name) == type, FileIcons.type(of: name) ?? "none")
        }
        check("every mark can be drawn", ["plain", "page"].allSatisfy { look in FileIcons.table!.types.values.allSatisfy { (FileIcons.mark(for: "x." + $0.endings[0], look: look)?.image.size.width ?? 0) == 16 } }, "\(FileIcons.table?.types.count ?? 0) types")
        check("the table and the setting have the same looks", FileIcons.table?.looks == ["colour", "plain", "page", "simple"])
        check("in colour: the mark of the type, tinted; a folder and an unknown file as before", icon("report.md").tint != nil && icon("refs.bib").tint != nil && icon("figures").tint == nil && icon("letter.docx").tint == nil)
        let coloured = icon("report.md").image, shots = CommandLine.arguments.firstIndex(of: "--png").flatMap { $0 + 1 < CommandLine.arguments.count ? CommandLine.arguments[$0 + 1] : nil }
        for look in ["colour", "plain", "page", "simple"] {
            Settings.set("fileIcons", look)
            PDFSmoke.wait(0.1) { false }
            let now = icon("report.md"), same = now.image === coloured
            check("the look \(look) is taken at once", (now.tint != nil) == (look == "colour") && same == (look == "colour" || look == "plain") && side.files.selectedRow == names().firstIndex(of: "report.md"))
            if let shots { picture(side.view, shots + "/icons-\(look).png") }
        }
        Settings.set("fileIcons", "colour")
        Settings.set("color.fileText", "#102030,#405060")
        check("a group has the colour that is set for it", Palette.hex(Palette.resolved("fileText", dark: false)) == "#102030" && Palette.hex(Palette.resolved("fileText", dark: true)) == "#405060" && Palette.forPage().contains("\"fileText\":[\"#102030\",\"#405060\"]"), Palette.forPage())
        Settings.remove(["color.fileText"]); Settings.set("fileIcons", usual)

        // the outline follows the caret and the typing
        func caret(_ word: String) { tv.setSelectedRange(NSRange(location: (tv.string as NSString).range(of: word).location, length: 0)) }
        caret("title: T")
        check("before the first heading none is marked", side.outline.selectedRow == -1)
        caret("more")
        check("the heading over the caret is marked", side.outline.selectedRow == 1, "\(side.outline.selectedRow)")
        let read = side.readings
        for ch in "# New\n\n" { tv.insertText(String(ch), replacementRange: NSRange(location: tv.selectedRange().location, length: 0)) }
        check("typing brings a new heading, read once", wait(5) { side.headings.map(\.title) == ["Intro", "Aim", "New", "End"] } && side.readings == read + 1, "\(side.headings.map(\.title)) \(side.readings - read)")
        side.outline.selectRowIndexes([3], byExtendingSelection: false)
        _ = side.outline.target?.perform(side.outline.action, with: side.outline)
        check("a heading that is chosen is gone to", (tv.string as NSString).substring(from: tv.selectedRange().location).hasPrefix("# End"))
        if let i = CommandLine.arguments.firstIndex(of: "--png"), i + 1 < CommandLine.arguments.count { picture(c.split.view, CommandLine.arguments[i + 1] + "/window.png"); picture(side.view, CommandLine.arguments[i + 1] + "/sidebar.png") }

        // the folder
        write("new.md", "# New file\n")
        check("a file that another program adds appears", wait(10) { names().contains("new.md") }, "\(names())")
        func node(_ path: String) -> SidebarController.Node? { side.roots.first { $0.path == path } }
        side.files.expandItem(node("parts"))
        check("a folder that is opened shows its files as the Finder orders them", names().filter { $0.hasPrefix("parts/") } == ["parts/01-one.md", "parts/2-two.md", "parts/10-ten.md"], "\(names())")
        try! fm.removeItem(at: dir.appendingPathComponent("new.md"))
        check("... and stays open when the list changes", wait(10) { !names().contains("new.md") } && names().contains("parts/2-two.md"))

        // a second file: a tab of the same window, the same server
        side.open("parts/01-one.md")
        var second: EditorDocument?
        check("a click opens the file", wait(10) { second = NSDocumentController.shared.documents.compactMap { $0 as? EditorDocument }.first { $0.fileURL?.lastPathComponent == "01-one.md" }; return second?.controller != nil })
        guard let two = second?.controller else { print("SIDEBAR SMOKE FAILED"); exit(1) }
        check("as a tab beside this one", two.window!.tabGroup === c.window!.tabGroup && c.window!.tabGroup?.windows.count == 2)
        check("with the sidebar, as the window it came from", two.split.sidebarShown && two.sidebar.isActive)
        check("one server for both, and the list is there without waiting", two.sidebar.server === side.server && FolderServer.running == 1 && two.sidebar.files.numberOfRows > 5)
        let marked = two.sidebar.files.item(atRow: two.sidebar.files.selectedRow) as? SidebarController.Node
        check("the part is marked in its folder", marked?.path == "parts/01-one.md", marked?.path ?? "none")
        let documents = NSDocumentController.shared.documents.count
        two.sidebar.open("report.md")
        PDFSmoke.wait(0.5) { false }
        check("a click on an open file opens nothing twice", NSDocumentController.shared.documents.count == documents)
        side.open("setup.yaml")
        func yaml() -> EditorDocument? { NSDocumentController.shared.documents.compactMap { $0 as? EditorDocument }.first { $0.fileURL?.lastPathComponent == "setup.yaml" } }
        check("a YAML file opens here too", wait(10) { yaml()?.controller?.sidebar.isActive == true }, "\(NSDocumentController.shared.documents.map { $0.displayName ?? "" })")
        check("a file without headings says so, at the top of the outline", wait(5) { yaml()?.controller?.sidebar.bare.isHidden == false }
              && { guard let s = yaml()?.controller?.sidebar, let part = s.bare.superview else { return false }; part.layoutSubtreeIfNeeded(); return s.bare.frame.height > 0 && part.bounds.maxY - s.bare.frame.maxY < 40 }(),
              "\(yaml()?.controller?.sidebar.bare.frame ?? .zero) in \(yaml()?.controller?.sidebar.bare.superview?.bounds ?? .zero)")
        check("a # in it is no heading", yaml()?.controller?.sidebar.headings.isEmpty == true, "\(yaml()?.controller?.sidebar.headings.map(\.title) ?? [])")
        NSDocumentController.shared.documents.first { $0.fileURL?.lastPathComponent == "setup.yaml" }?.close()

        // the end
        second?.close()
        check("a closed tab leaves the server to the other one", FolderServer.running == 1 && side.server?.state == .ready)
        c.toggleSidePanel(nil)
        check("hidden: the server ends, the text has the room again", !c.split.sidebarShown && !side.isActive && FolderServer.running == 0 && !Settings.flag("sidebarShown"))
        c.window!.layoutIfNeeded()
        check("... all of it", c.content.frame.width == full, "\(c.content.frame.width) \(full)")

        // without pdfmd
        FolderServer.commandOverride = "/usr/bin/false"
        c.toggleSidePanel(nil)
        check("without pdfmd it says so and offers to try again; the outline is there all the same", wait(20) { side.note.stringValue.hasPrefix("The files need pdfmd") } && !side.again.isHidden && wait(5) { side.outline.numberOfRows == 4 }, side.note.stringValue)
        FolderServer.commandOverride = own
        side.again.performClick(nil)
        check("Try Again finds it", wait(30) { side.server?.state == .ready } && side.files.numberOfRows > 5 && side.note.isHidden, side.note.stringValue)
        doc.updateChangeCount(.changeCleared)
        doc.close()
        check("closing the window ends the server", FolderServer.running == 0)

        // a document that is nowhere yet
        guard let new = try? NSDocumentController.shared.openUntitledDocumentAndDisplay(false) as? EditorDocument else { print("FAIL untitled"); exit(1) }
        if new.windowControllers.isEmpty { new.makeWindowControllers() }
        check("a new document opens with the sidebar, as the last window had it", new.controller!.sidebar.isActive && new.controller!.sidebar.note.stringValue.hasPrefix("Save the document"), new.controller!.sidebar.note.stringValue)
        check("and starts nothing", FolderServer.running == 0)
        new.controller!.window!.layoutIfNeeded()
        PDFSmoke.wait(0.3) { false }
        check("a window that opens with the sidebar gives the files their half too", abs(share(new.controller!.sidebar) - 50) <= 1, "\(share(new.controller!.sidebar)) %")
        var size = new.controller!.window!.frame
        size.size.height -= 200
        new.controller!.window!.setFrame(size, display: false)
        new.controller!.window!.layoutIfNeeded()
        check("... and in a lower window as well", abs(share(new.controller!.sidebar) - 50) <= 1, "\(share(new.controller!.sidebar)) %")
        new.close()
        print(failures == 0 ? "SIDEBAR SMOKE OK" : "SIDEBAR SMOKE FAILED (\(failures))")
        exit(failures == 0 ? 0 : 1)
    }

    static func picture(_ view: NSView, _ path: String) {
        view.layoutSubtreeIfNeeded()
        guard let rep = view.bitmapImageRepForCachingDisplay(in: view.bounds) else { return }
        view.cacheDisplay(in: view.bounds, to: rep)
        try? rep.representation(using: .png, properties: [:])?.write(to: URL(fileURLWithPath: path))
    }
}
