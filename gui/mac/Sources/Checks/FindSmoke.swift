import Cocoa

/// `pdfmdedit --smoke-find CASES [FOLDER]`: Find and Replace against the cases both clients share (tests/fixtures/find-cases.json), then the bar in an editor window
/// (never shown). With a folder it leaves pictures of the bar there.
enum FindSmoke {
    static func run(_ cases: String, _ pictures: String?) {
        NSApplication.shared.setActivationPolicy(.prohibited)
        var failures = 0
        func check(_ name: String, _ ok: Bool, _ detail: String = "") {
            print("\(ok ? "ok  " : "FAIL") \(name) \(ok ? "" : detail)")
            if !ok { failures += 1 }
        }
        let finds = ((try? JSONSerialization.jsonObject(with: Data(contentsOf: URL(fileURLWithPath: cases)))) as? [String: Any])?["cases"] as? [[Any]] ?? []
        for (kind, end) in [("LF", "\n"), ("CRLF", "\r\n"), ("CR", "\r")] {
            let wrong = finds.compactMap { c -> String? in
                func own(_ s: String) -> String { s.replacingOccurrences(of: "\n", with: end) }
                let flags = c[2] as! String, text = own(c[0] as! String) as NSString, sheet = Find.Sheet(text)
                let find = Find(text: c[1] as! String, regex: flags.contains("r"), matchCase: flags.contains("c"), word: flags.contains("w"))
                var said: String?, after: String?
                if let hits = try? find.all(in: sheet) {
                    said = hits.reversed().reduce(text) { $0.replacingCharacters(in: $1.range, with: "⟦\($0.substring(with: $1.range))⟧") as NSString } as String
                    if let by = c[4] as? String, let put = try? find.put(by, lineEnd: end) { after = hits.reversed().reduce(text) { $0.replacingCharacters(in: $1.range, with: put.text($1.match, in: sheet.text)) as NSString } as String }
                    if hits.contains(where: { sheet.there(NSRange(location: sheet.here($0.range.location), length: 0)).location != $0.range.location }) { return "\(c[6]): the places do not go back" }
                }
                return said == (c[3] as? String).map(own) && after == (c[5] as? String).map(own) ? nil : "\(c[6]): \(said.debugDescription), \(after.debugDescription)"
            }
            check("the \(finds.count) shared cases of Find and Replace, lines ending in \(kind)", !finds.isEmpty && wrong.isEmpty, wrong.first ?? "")
        }
        let each = Find.Sheet("a\r\nb\r\n"), space = Find(text: "\\s", regex: true)
        check("a Windows line end is one character to an expression", (try? space.all(in: each).map(\.range)) == [NSRange(location: 1, length: 2), NSRange(location: 4, length: 2)])
        let began = Date(), endless = Find.Sheet(String(repeating: "a", count: 40) + "b" as NSString)
        _ = try? Find(text: "(a+)+$", regex: true).all(in: endless, stop: { Date().timeIntervalSince(began) > 0.3 })
        check("an expression without an end can be stopped", Date().timeIntervalSince(began) < 3, "\(Date().timeIntervalSince(began)) s")

        let dir = URL(fileURLWithPath: NSTemporaryDirectory()).appendingPathComponent("colophon-smoke-find-\(getpid())")
        try! FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)
        defer { try? FileManager.default.removeItem(at: dir) }
        func open(_ name: String, _ text: String) -> EditorWindowController {
            let url = dir.appendingPathComponent(name)
            try! Data(text.utf8).write(to: url)
            guard let c = Smoke.open(url)?.controller else { print("FAIL open \(name)"); exit(1) }
            return c
        }
        let c = open("a.md", "One two one\ntwo ONE\nx one\n"), tv = c.parts.textView, bar = c.find!, window = c.window!
        func settle() { _ = PDFSmoke.wait(8) { !bar.busy }; PDFSmoke.spin(0.05) }
        func menu(_ id: String) { let a = CommandTable.actions[id]!, item = NSMenuItem(); item.tag = a.tag; tv.performTextFinderAction(item); settle() }
        func type(_ f: FindField, _ s: String) { f.selectAll(nil); f.insertText(s, replacementRange: f.selectedRange()); settle() }
        func key(_ f: FindField, _ code: UInt16, _ chars: String, _ flags: NSEvent.ModifierFlags = []) {
            f.keyDown(with: NSEvent.keyEvent(with: .keyDown, location: .zero, modifierFlags: flags, timestamp: 0, windowNumber: window.windowNumber, context: nil, characters: chars, charactersIgnoringModifiers: chars, isARepeat: false, keyCode: code)!); settle()
        }
        func chosen() -> String { (tv.string as NSString).substring(with: tv.selectedRange()) }
        func rules(regex: Bool = false, matchCase: Bool = false, word: Bool = false) { bar.query = Find(text: bar.what.words, regex: regex, matchCase: matchCase, word: word); bar.look(move: true); settle() }
        func picture(_ name: String) {
            guard let pictures, let view = window.contentView, let rep = view.bitmapImageRepForCachingDisplay(in: view.bounds) else { return }
            view.layoutSubtreeIfNeeded(); PDFSmoke.spin(0.1); view.cacheDisplay(in: view.bounds, to: rep)
            try? rep.representation(using: .png, properties: [:])?.write(to: URL(fileURLWithPath: pictures).appendingPathComponent(name + ".png"))
        }

        let tall = c.parts.scroll.frame.height
        menu("edit.find")
        check("Find opens the bar over the text and takes the keys", !bar.isHidden && window.firstResponder === bar.what && c.parts.scroll.frame.height < tall && bar.frame.minY >= c.parts.scroll.frame.maxY, "\(bar.frame) \(c.parts.scroll.frame)")
        type(bar.what, "one")
        check("typing finds every match and selects the first", bar.saying == "1 of 4" && chosen() == "One" && window.firstResponder === bar.what, "\(bar.saying), \(chosen())")
        let marks = tv.subviews.compactMap { $0 as? FindMarks }.first
        check("the matches on the screen are marked", marks?.isHidden == false && marks?.boxes.count == 4, "\(marks?.boxes.count ?? -1)")
        picture("1-find")
        key(bar.what, 36, "\r"); let second = bar.saying; key(bar.what, 36, "\r", .shift); key(bar.what, 36, "\r", .shift)
        check("Return goes on, Shift+Return back, and past the first to the last", second == "2 of 4" && bar.saying == "4 of 4", "\(second), \(bar.saying)")
        menu("edit.findNext"); check("Find Next goes on from the last to the first", bar.saying == "1 of 4", bar.saying)
        rules(matchCase: true); let cased = bar.saying; rules(word: true); type(bar.what, "tw")
        check("case and whole words narrow it down", cased.hasSuffix("of 2") && bar.saying == "Not found", "\(cased), \(bar.saying)")
        rules(regex: true); type(bar.what, "(o")
        check("a broken expression says so", bar.saying == "Not a valid expression" && bar.hits.isEmpty, bar.saying)
        type(bar.what, #"^(\w+) (\w+)"#); menu("edit.replace"); type(bar.by, "$2 $1"); picture("2-replace")
        tv.setSelectedRange(NSRange(location: 0, length: 0)); key(bar.by, 36, "\r"); key(bar.by, 36, "\r")
        check("Replace changes the selected match and goes to the next", tv.string.hasPrefix("two One one\ntwo ONE\n") && chosen() == "two ONE", tv.string.debugDescription)
        bar.replaceAll(nil); settle(); settle()
        let all = tv.string, told = bar.saying
        c.document?.undoManager??.undo(); PDFSmoke.spin(0.4); settle()
        check("Replace All is one step for Undo, and leaves Replace a step of its own", all == "One two one\nONE two\none x\n" && told == "3 replaced" && tv.string == "two One one\ntwo ONE\nx one\n", "\(all.debugDescription) \(told) \(tv.string.debugDescription)")
        bar.what.undoManager?.undo(); check("a field has an Undo of its own", tv.string == "two One one\ntwo ONE\nx one\n")
        rules(); type(bar.what, "one\ntwo"); key(bar.what, 36, "\r", .option)
        check("a search over two lines, typed with Option+Return", bar.what.words == "one\ntwo\n" && bar.what.rows == 3, bar.what.words.debugDescription)
        type(bar.what, "one"); bar.list(true)
        check("the list shows every match with its line", bar.rows == ["1\ttwo One one", "1\ttwo One one", "2\ttwo ONE", "3\tx one"], "\(bar.rows)")
        picture("3-list")
        bar.choose(2); PDFSmoke.spin(0.05); check("... and a click goes there", chosen() == "ONE" && bar.saying == "3 of 4" && window.firstResponder === tv, "\(chosen()), \(bar.saying)")
        tv.insertText("on\n", replacementRange: NSRange(location: 0, length: 0)); PDFSmoke.spin(Double(Settings.int("statusDelayMs")) / 1000 + 0.2); settle()
        check("an edit moves the matches, and they are looked for again", bar.saying == "3 of 4" && chosen() == "ONE" && bar.rows.map { $0.prefix(1) } == ["2", "2", "3", "4"], "\(bar.saying) \(bar.rows)")
        bar.list(false)
        tv.setSelectedRange(NSRange(location: 3, length: 3)); menu("edit.findSelection")
        check("Use Selection for Find", bar.what.words == "two" && bar.saying == "1 of 2", "\(bar.what.words), \(bar.saying)")
        window.setContentSize(NSSize(width: 420, height: 400)); picture("4-narrow")
        NSApplication.shared.appearance = NSAppearance(named: .aqua); PDFSmoke.spin(0.3); window.setContentSize(NSSize(width: 700, height: 400)); bar.list(true); picture("5-light"); bar.list(false)
        bar.what.cancelOperation(nil)
        let gone = PDFSmoke.wait(3) { bar.isHidden && marks?.isHidden == true && window.firstResponder === tv && bar.frame.height == 0 }
        check("Esc closes the bar, its marks go and the text has the keys", gone, "hidden \(bar.isHidden), marks hidden \(marks?.isHidden == true), text has the keys \(window.firstResponder === tv), height \(bar.frame.height)")

        let w = open("w.md", "one\r\ntwo\r\n"), wt = w.parts.textView
        w.find.open(replace: true); check("the next window starts with the last words", w.find.what.words == "two", w.find.what.words)
        w.find.query = Find(text: "$", regex: true); w.find.by.words = #"!\n"#; w.find.replaceAll(nil); _ = PDFSmoke.wait(5) { !w.find.busy }; PDFSmoke.spin(0.1)
        check("a Windows file keeps its line ends", wt.string == "one!\r\n\r\ntwo!\r\n\r\n!\r\n", wt.string.debugDescription)
        let e = open("e.md", String(repeating: "a", count: 40) + "b")
        Settings.store.set(1, forKey: "findSeconds")
        e.find.open(replace: false); e.find.query = Find(text: "(a+)+$", regex: true); e.find.look(move: true)
        let asked = Date(); _ = PDFSmoke.wait(5) { !e.find.busy }
        check("an expression without an end is stopped after its time", e.find.saying == "Stopped after 1 s" && Date().timeIntervalSince(asked) < 3, "\(e.find.saying) \(Date().timeIntervalSince(asked))")
        Settings.store.removeObject(forKey: "findSeconds")
        let m = open("m.md", "cafe\u{301} e\r\n\r\ne"), mt = m.parts.textView
        func swap(_ c: EditorWindowController, _ q: Find, _ by: String) { c.find.query = q; c.find.by.words = by; c.find.replaceAll(nil); _ = PDFSmoke.wait(10) { !c.find.busy }; PDFSmoke.spin(0.05); _ = PDFSmoke.wait(10) { !c.find.busy } }
        m.find.open(replace: true); swap(m, Find(text: "e"), "a"); let accents = NSString(string: mt.string).copy() as! NSString          // the view's own string goes on changing
        swap(m, Find(text: #"\R+"#, regex: true), "-"); let joined = NSString(string: mt.string).copy() as! NSString
        check("a letter with an accent of its own, and every kind of line end", accents.isEqual(to: "cafa\u{301} a\r\n\r\na") && joined.isEqual(to: "cafa\u{301} a-a"), "\(accents) \(joined)")
        let l = open("l.md", String(repeating: "word and more ", count: 80_000) + "\nword\n"), long = Bench.now()
        l.find.open(replace: false); l.find.query = Find(text: "word"); l.find.list(true); l.find.look(move: true); _ = PDFSmoke.wait(20) { !l.find.busy }
        let took = Bench.ms(since: long)
        check("a line of a million characters", l.find.saying.filter(\.isNumber) == "180001" && l.find.hits.count == 80_001 && l.find.rows.count == Settings.int("findListMost") + 1 && took < 5000, "\(l.find.saying) \(l.find.rows.count) \(took) ms")
        print(String(format: "     80,001 matches in one long line, with the list: %.0f ms", took))
        let b = open("b.md", String(repeating: "a line of text with the word sample in it\n", count: 100_000)), before = Bench.now()
        b.find.open(replace: true); b.find.query = Find(text: "word"); b.find.by.words = "term"; b.find.look(move: true); _ = PDFSmoke.wait(20) { !b.find.busy }
        let found = Bench.ms(since: before), then = Bench.now(); b.find.replaceAll(nil); _ = PDFSmoke.wait(60) { b.find.saying.hasSuffix("replaced") }
        let made = Bench.ms(since: then), back = Bench.now(); b.document?.undoManager??.undo()
        print(String(format: "     100,000 matches in 4 MB: found in %.0f ms, replaced in %.0f ms, taken back in %.0f ms", found, made, Bench.ms(since: back)))
        check("... every one of them, and back", b.find.saying.filter(\.isNumber) == "100000" && b.find.saying.hasSuffix("replaced"), b.find.saying)
        check("... the text is what it was", b.parts.textView.string.hasPrefix("a line of text with the word sample") && !b.parts.textView.string.contains("term"))
        print(failures == 0 ? "FIND SMOKE OK" : "FIND SMOKE FAILED (\(failures))")
        exit(failures == 0 ? 0 : 1)
    }
}
