import Cocoa

/// `pdfmdedit --smoke-insert CASES`: Insert and Format against the cases all clients share (tests/fixtures/insert-cases.json), then in an editor window (never shown):
/// the menu's commands do what the cases say, one undo takes a command back, a Windows file keeps its line ends, a read-only file is left alone.
enum InsertSmoke {
    static func run(_ cases: String) {
        NSApplication.shared.setActivationPolicy(.prohibited)
        var failures = 0
        func check(_ name: String, _ ok: Bool, _ detail: String = "") {
            print("\(ok ? "ok  " : "FAIL") \(name) \(detail)")
            if !ok { failures += 1 }
        }
        /// "a «word» b" as a text and its selection, and back.
        func read(_ s: String) -> (NSString, NSRange) {
            let from = (s as NSString).range(of: "«").location, to = (s as NSString).range(of: "»").location - 1
            return (s.replacingOccurrences(of: "«", with: "").replacingOccurrences(of: "»", with: "") as NSString, NSRange(location: from, length: to - from))
        }
        func shown(_ text: NSString, _ s: NSRange) -> String {
            let marked = NSMutableString(string: text)
            marked.insert("»", at: NSMaxRange(s)); marked.insert("«", at: s.location)
            return marked as String
        }
        let list = (try? JSONSerialization.jsonObject(with: Data(contentsOf: URL(fileURLWithPath: cases)))) as? [[String: Any]] ?? []
        var wrong: [String] = []
        for c in list {
            let key = c["key"] as? String, command = CommandTable.shared.commands[c["command"] as? String ?? ""]?.insert, tabs = c["indent"] as? [String: Any]
            guard key != nil || command != nil else { wrong.append("\(c["command"] ?? "a case") puts nothing in"); continue }
            let indent = Insert.Indent(width: tabs?["width"] as? Int ?? 4, spaces: tabs?["spaces"] as? Bool ?? true)
            var (text, selection) = read(c["text"] as! String), last: Insert.Last?
            for want in (c["after"] as! [Any]).map({ $0 as? String }) {
                let edit = key.map { Insert.key($0, in: text, selection: selection, indent: indent) } ?? Insert.edit(command!, in: text, selection: selection, last: last, indent: indent)
                guard let e = edit, let want else {
                    if edit != nil || want != nil { wrong.append("\(c["why"]!): \(edit == nil ? "nothing" : "an edit"), wanted \(want ?? "nothing")") }
                    break
                }
                (text, selection, last) = (text.replacingCharacters(in: e.range, with: e.put) as NSString, e.selection, e.last)
                if shown(text, selection) != want { wrong.append("\(c["why"]!): \(shown(text, selection).debugDescription), wanted \(want.debugDescription)"); break }
            }
        }
        check("the \(list.count) shared cases", !list.isEmpty && wrong.isEmpty, wrong.first ?? "")
        let beside = URL(fileURLWithPath: cases).deletingLastPathComponent().appendingPathComponent("place-cases.json")
        let places = (try? JSONSerialization.jsonObject(with: Data(contentsOf: beside))) as? [String: Any], reads = places?["read"] as? [[Any]] ?? [], offsets = places?["offset"] as? [[Any]] ?? []
        wrong = reads.filter { c in Places.read(c[0] as! String, lines: c[1] as! Int).map { [$0.line, $0.column] } != c[2] as? [Int] }.map { "\($0)" }
            + offsets.filter { c in Places.offset(ofColumn: c[0] as! Int, in: c[1] as! String) != c[2] as! Int }.map { "\($0) \(Places.offset(ofColumn: $0[0] as! Int, in: $0[1] as! String))" }
        check("the \(reads.count + offsets.count) shared cases of a place", reads.count * offsets.count > 0 && wrong.isEmpty, wrong.first ?? "")
        let counts = (try? JSONSerialization.jsonObject(with: Data(contentsOf: beside.deletingLastPathComponent().appendingPathComponent("count-cases.json")))) as? [String: Any], texts = counts?["counts"] as? [[Any]] ?? []
        wrong = texts.flatMap { c -> [String] in
            let text = c[0] as! NSString, all = NSRange(location: 0, length: text.length), want = [c[1] as! Int, c[2] as! Int, c[3] as! Int], whole = Counts.of(text)
            var parts = Counts(), at = 0
            while at < text.length { at = parts.add(text, all, from: at, most: 1) }
            return [whole, parts].map { [$0.breaks, $0.words, $0.characters] }.filter { $0 != want }.map { "\(c[4]): \($0), not \(want)" }
        }
        check("the \(texts.count) shared cases of what is counted", !texts.isEmpty && wrong.isEmpty, wrong.first ?? "")
        let pairs = (try? JSONSerialization.jsonObject(with: Data(contentsOf: beside.deletingLastPathComponent().appendingPathComponent("pair-cases.json")))) as? [String: Any]
        let brackets = pairs?["brackets"] as? [[Any]] ?? [], words = pairs?["words"] as? [[Any]] ?? []
        wrong = brackets.compactMap { c in
            let given = c[0] as! NSString, caret = given.range(of: "|").location, text = given.replacingOccurrences(of: "|", with: "") as NSString
            let said = Pairs.bracket(in: text, at: caret, limit: c[1] as! Int).map { p in [p.at, p.other].reduce(text) { $0.replacingCharacters(in: NSRange(location: $1, length: 1), with: "X") as NSString } as String }
            return said == c[2] as? String ? nil : "\(c[3]): \(said ?? "nothing")"
        } + words.compactMap { c in
            let given = c[0] as! NSString, from = given.range(of: "⟦").location, to = given.range(of: "⟧").location - 1
            let text = given.replacingOccurrences(of: "⟦", with: "").replacingOccurrences(of: "⟧", with: "") as NSString
            let said = Pairs.word(in: text, NSRange(location: from, length: to - from)).map { word in
                Pairs.same(as: word, in: text, within: NSRange(location: 0, length: text.length), except: from).reversed().reduce(text) { $0.replacingCharacters(in: $1, with: "<\(word)>") as NSString } as String
            }
            return said == c[1] as? String ? nil : "\(c[2]): \(said ?? "nothing")"
        }
        check("the \(brackets.count + words.count) shared cases of what is marked at the caret", brackets.count * words.count > 0 && wrong.isEmpty, wrong.first ?? "")

        let fm = FileManager.default, dir = URL(fileURLWithPath: NSTemporaryDirectory()).appendingPathComponent("colophon-smoke-insert-\(getpid())")
        try! fm.createDirectory(at: dir, withIntermediateDirectories: true)
        defer { try? fm.removeItem(at: dir) }
        func open(_ name: String, _ bytes: Data) -> EditorWindowController {
            let url = dir.appendingPathComponent(name)
            try! bytes.write(to: url)
            guard let c = Smoke.open(url)?.controller else { print("FAIL open \(name)"); exit(1) }
            return c
        }
        func press(_ id: String, _ c: EditorWindowController) {
            let item = NSMenuItem(title: id, action: #selector(EditorWindowController.insertTemplate(_:)), keyEquivalent: "")
            item.identifier = NSUserInterfaceItemIdentifier(id)
            guard c.validateMenuItem(item) else { return }
            c.insertTemplate(item)
            RunLoop.current.run(until: Date().addingTimeInterval(0.05))        // the undo group closes
        }
        let c = open("a.md", Data("one word\n".utf8)), tv = c.parts.textView
        tv.setSelectedRange(NSRange(location: 4, length: 4))
        press("format.bold", c)
        check("Bold in the window", tv.string == "one **word**\n" && tv.selectedRange() == NSRange(location: 6, length: 4), "\(tv.string.debugDescription) \(tv.selectedRange())")
        check("it is an edit of the document", c.document?.isDocumentEdited == true)
        tv.undoManager?.undo()
        check("one undo takes it back", tv.string == "one word\n", tv.string.debugDescription)
        tv.setSelectedRange(NSRange(location: 8, length: 0))
        press("insert.div", c); press("insert.div", c)
        check("the same command again takes a block out", tv.string == "one word\n", tv.string.debugDescription)
        press("insert.div", c)
        tv.insertText("x", replacementRange: tv.selectedRange())
        press("insert.div", c)
        check("after typing in it, it is another block", tv.string.components(separatedBy: ":::").count == 5, tv.string.debugDescription)
        attached(URL(fileURLWithPath: cases).deletingLastPathComponent().appendingPathComponent("attach-cases.json"), dir, press, check)

        // the colours after an undo that brings the whole text back: the same as those of the text just opened (seen on the screen: `title:` stayed black)
        let front = "---\ntitle: The thesis\npriority: 1\npdfmd-options:\n  parts: chapters\n  pdf-engine: typst\n---\n\nLead of thesis.\n"
        let y = open("front.md", Data(front.utf8)), yv = y.parts.textView
        func settle(_ t: Double) { RunLoop.current.run(until: Date().addingTimeInterval(t)) }
        settle(0.5)
        y.parts.scroll.setFrameSize(NSSize(width: 420, height: 240))       // the points are counted one by one
        let fresh = Smoke.colouredPixels(y.parts.scroll)
        yv.setSelectedRange(NSRange(location: 0, length: 0))
        for part in ["\n\n", "# Aim", "\n\n", "We want one word"] { yv.insertText(part, replacementRange: yv.selectedRange()); settle(0.05) }
        yv.setSelectedRange(NSRange(location: 21, length: 4))
        press("format.bold", y); press("insert.div", y)
        settle(0.5); _ = Smoke.colouredPixels(y.parts.scroll)
        for _ in 0..<8 { yv.undoManager?.undo() }
        settle(0.5)
        check("undone, the text is the old one", yv.string == front, yv.string.debugDescription)
        let after = Smoke.colouredPixels(y.parts.scroll)
        check("... and has its colours again", fresh > 0 && after == fresh, "\(after) coloured pixels, \(fresh) before")

        let w = open("windows.md", Data("one\r\ntwo\r\n".utf8)), wv = w.parts.textView
        wv.setSelectedRange(NSRange(location: 0, length: 3))
        press("insert.codeBlock", w)
        check("a Windows file gets Windows line ends", wv.string == "```\r\none\r\n```\r\n\r\ntwo\r\n", wv.string.debugDescription)
        press("insert.codeBlock", w)
        check("... and gives them back", wv.string == "one\r\ntwo\r\n", wv.string.debugDescription)
        wv.setSelectedRange(NSRange(location: 6, length: 0))
        press("format.heading2", w); press("format.list", w)
        check("a heading and a list in it", wv.string == "one\r\n- ## two\r\n", wv.string.debugDescription)

        let r = open("latin.md", Data([0x61, 0xe9, 0x62])), before = r.parts.textView.string
        press("format.bold", r)
        check("a read-only file is left alone", r.parts.textView.string == before)

        if let menu = c.bar.insertItem?.menu {
            c.bar.menuNeedsUpdate(menu)
            check("the bar's Insert has the Insert menu's commands", menu.items.first { !$0.isSeparatorItem }?.title == "Comment" && menu.items.contains { $0.title == "Table…" } && menu.items.contains { $0.title == "Citation" },
                  "\(menu.items.map(\.title))")
        } else { check("the bar has Insert", false) }
        print(failures == 0 ? "INSERT SMOKE OK" : "INSERT SMOKE FAILED (\(failures))")
        exit(failures == 0 ? 0 : 1)
    }

    /// Image and Table: the shared cases, then in a window, the panels answered here and the server a real one.
    private static func attached(_ shared: URL, _ dir: URL, _ press: (String, EditorWindowController) -> Void, _ check: (String, Bool, String) -> Void) {
        let cases = (try? JSONSerialization.jsonObject(with: Data(contentsOf: shared))) as? [[String: Any]] ?? []
        let wrong = cases.compactMap { c -> String? in
            let link = c["link"] as? String ?? "", made: Insert.Command
            switch c["make"] as? String {
            case "picture": made = Attach.picture(link, c["chosen"] as? String ?? "")
            case "linked": made = Attach.linked(link)
            case "empty": made = Attach.empty(columns: c["columns"] as? Int ?? 0, rows: c["rows"] as? Int ?? 0)
            default: made = Attach.filled(Attach.rows(c["csv"] as? String ?? ""))
            }
            return made.text == c["text"] as? String ? nil : "\(c["why"] ?? ""): \(made.text ?? "nil")"
        }
        check("the \(cases.count) shared cases of what Image and Table put in", !cases.isEmpty && wrong.isEmpty, wrong.first ?? "")

        let fm = FileManager.default, project = dir.appendingPathComponent("project"), other = dir.appendingPathComponent("elsewhere")
        for d in [project.appendingPathComponent("figs"), other] { try! fm.createDirectory(at: d, withIntermediateDirectories: true) }
        let inside = project.appendingPathComponent("figs/in it.png"), outside = other.appendingPathComponent("new.png"), csv = other.appendingPathComponent("m.csv"), file = project.appendingPathComponent("doc.md")
        try! Data([1, 2]).write(to: inside); try! Data([3]).write(to: outside); try! Data("a,b\n1,2\n".utf8).write(to: csv); try! Data("the pot\n".utf8).write(to: file)
        guard let c = Smoke.open(file)?.controller else { check("a window for Image", false, ""); return }
        let tv = c.parts.textView, a = c.attacher
        var asked: [String] = []
        a.answer = { asked.append($0); return 0 }
        func wait(_ ok: () -> Bool) -> Bool { PDFSmoke.wait(30, ok) }
        a.chosen = { nil }
        press("insert.image", c)
        check("Image, cancelled: the text stays", tv.string == "the pot\n" && !(c.document?.isDocumentEdited ?? true), tv.string)
        tv.setSelectedRange(NSRange(location: 0, length: 7)); a.chosen = { inside }
        press("insert.image", c)
        check("a picture of the project is linked where it is, the selected text its caption", wait { tv.string == "![the pot](<figs/in it.png>)\n" }, "\(tv.string) \(asked)")
        RunLoop.current.run(until: Date().addingTimeInterval(0.05))
        tv.undoManager?.undo()
        check("... in one step for Undo", tv.string == "the pot\n", tv.string)
        tv.setSelectedRange(NSRange(location: 7, length: 0)); a.chosen = { outside }
        press("insert.image", c)
        check("one from elsewhere is copied beside the text", wait { tv.string == "the pot![](images/doc-1.png)\n" } && fm.contentsEqual(atPath: outside.path, andPath: project.appendingPathComponent("images/doc-1.png").path), "\(tv.string) \(asked)")
        let copy = project.appendingPathComponent("tables/m.csv").path, was = tv.string
        a.chosen = { csv }; a.answer = { asked.append($0); return 3 }
        press("insert.table", c); a.sheet?.takeFile()
        check("a table's file from elsewhere: it says so first", wait { asked.last == "m.csv is not in this project" }, "\(asked)")
        check("... cancelled, nothing is copied or put in", !fm.fileExists(atPath: copy) && tv.string == was, tv.string)
        for (button, want) in [(0, "::: {.csv file=\"tables/m.csv\"}\n:::"), (1, "| a | b |\n|---|---|\n| 1 | 2 |")] {
            tv.setSelectedRange(NSRange(location: (tv.string as NSString).length, length: 0)); a.chosen = { csv }; a.answer = { asked.append($0); return button }
            press("insert.table", c)
            let sheet = a.sheet
            check("Table asks for its size", sheet?.grid.words == "3 columns, 3 rows with the head", sheet?.grid.words ?? "no sheet")
            if button == 0, let folder = ProcessInfo.processInfo.environment["COLOPHON_SHOTS"], let view = sheet?.contentView {      // a picture of the sheet, for a look
                for (name, look) in [("light", NSAppearance.Name.aqua), ("dark", .darkAqua)] {
                    sheet?.appearance = NSAppearance(named: look)
                    view.layoutSubtreeIfNeeded(); PDFSmoke.spin(0.1)
                    guard let rep = view.bitmapImageRepForCachingDisplay(in: view.bounds) else { continue }
                    view.cacheDisplay(in: view.bounds, to: rep)
                    try? rep.representation(using: .png, properties: [:])?.write(to: URL(fileURLWithPath: folder).appendingPathComponent("table-\(name).png"))
                }
            }
            sheet?.takeFile()
            check("a CSV \(button == 0 ? "is linked" : "stands there as text")", wait { tv.string.contains(want) }, "\(tv.string) \(asked)")
            check("... \(button == 0 ? "after a warning, as a copy" : "without one, the project has it now")", asked.last == (button == 0 ? "m.csv is not in this project" : "m.csv") && fm.contentsEqual(atPath: csv.path, andPath: copy), "\(asked)")
        }
        let far = other.appendingPathComponent("far \"1\".csv"), store = dir.appendingPathComponent("data"), before = ProcessInfo.processInfo.environment["XDG_DATA_HOME"]
        try! Data("a,b\n1,2\n".utf8).write(to: far)
        setenv("XDG_DATA_HOME", store.path, 1)              // the list of what a document may read: never the real one
        a.chosen = { far }; a.answer = { asked.append($0); return 2 }
        tv.setSelectedRange(NSRange(location: (tv.string as NSString).length, length: 0))
        press("insert.table", c); a.sheet?.takeFile()
        check("the original itself can be linked", wait { tv.string.contains("::: {.csv file=\"../elsewhere/far \\\"1\\\".csv\"}\n:::") }, "\(tv.string) \(asked)")
        let lists = (fm.enumerator(at: store, includingPropertiesForKeys: nil)?.allObjects as? [URL] ?? []).filter { $0.pathExtension == "json" }
        let list = lists.count == 1 ? (try? JSONSerialization.jsonObject(with: Data(contentsOf: lists[0]))) as? [String: Any] : nil
        check("... pdfmd lets this document read it, and it is not copied", list?["document"] as? String == Attach.real(file) && list?["files"] as? [String] == [Attach.real(far)]
              && !fm.fileExists(atPath: project.appendingPathComponent("tables/far \"1\".csv").path), "\(lists) \(String(describing: list))")
        let kept = tv.string, gone = other.appendingPathComponent("gone.csv"), questions = asked.count
        try! Data("a,b\n1,2\n".utf8).write(to: gone)
        a.chosen = { gone }; a.answer = { asked.append($0); if $0.hasSuffix("project") { try? fm.removeItem(at: gone) }; return 2 }
        press("insert.table", c); a.sheet?.takeFile()
        check("... and when pdfmd refuses, it says so and the text stays", wait { asked.last == "gone.csv was not linked." } && tv.string == kept, "\(asked.dropFirst(questions))")
        if let before { setenv("XDG_DATA_HOME", before, 1) } else { unsetenv("XDG_DATA_HOME") }
        press("insert.table", c)
        if let sheet = a.sheet {
            sheet.wide.stringValue = "12"; sheet.high.stringValue = "40"
            sheet.controlTextDidChange(Notification(name: NSControl.textDidChangeNotification, object: sheet.high))
            check("any size can be typed, past the boxes", sheet.grid.columns == 12 && sheet.grid.rows == 40, sheet.grid.words)
            sheet.grid.keyDown(with: NSEvent.keyEvent(with: .keyDown, location: .zero, modifierFlags: [.function, .numericPad], timestamp: 0, windowNumber: 0, context: nil, characters: "\u{F703}", charactersIgnoringModifiers: "\u{F703}", isARepeat: false, keyCode: 124)!)
            check("... and the arrow keys go on from there", sheet.grid.columns == 13 && sheet.wide.stringValue == "13", sheet.wide.stringValue)
            sheet.grid.take(columns: 200, rows: 200); sheet.put()
            let before = tv.string; a.answer = { asked.append($0); return 1 }
            check("a very large one is asked about, and not put in without a yes", wait { asked.last?.hasPrefix("A table of 40") == true } && tv.string == before, asked.last ?? "")
        }
        press("insert.table", c)
        a.sheet?.grid.take(columns: 2, rows: 1); a.sheet?.put()
        check("an empty table of the size that was chosen", wait { tv.string.contains("|   |   |\n|---|---|\n|   |   |") }, tv.string)
        check("the server that was started for it is gone", wait { FolderServer.running == 0 }, "")
        c.document?.updateChangeCount(.changeCleared)
    }
}
