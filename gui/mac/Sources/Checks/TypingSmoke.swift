import Cocoa

/// `pdfmdedit --smoke-typing [--png DIR]`: how lines stand and what the keys do in an editor window (never shown), in both text engines.
enum TypingSmoke {
    private static var failures = 0, engine = 2
    private static func check(_ name: String, _ ok: Bool, _ detail: @autoclosure () -> String = "") {
        print("\(ok ? "ok  " : "FAIL") \(name) \(ok ? "" : detail())")
        if !ok { failures += 1 }
    }
    private static func turn() { RunLoop.current.run(until: Date().addingTimeInterval(0.02)) }
    private static let before = Settings.store.volatileDomain(forName: UserDefaults.argumentDomain)
    private static func set(_ more: [String: Any]) {
        Settings.store.setVolatileDomain(before.merging(["textKit": engine, "reloadOnDiskChange": 0, "lineNumbers": 1, "statusBar": 1, "wrapLines": 1]) { $1 }.merging(more) { $1 }, forName: UserDefaults.argumentDomain)
    }

    static func run() {
        NSApplication.shared.setActivationPolicy(.prohibited)
        let args = CommandLine.arguments, pictures = args.firstIndex(of: "--png").flatMap { $0 + 1 < args.count ? URL(fileURLWithPath: args[$0 + 1]) : nil }
        let only = args.firstIndex(of: "--only").flatMap { $0 + 1 < args.count ? args[$0 + 1] : nil }        // one part, such as `--only numbers`
        let dir = FileManager.default.temporaryDirectory.appendingPathComponent("colophon-smoke-typing-\(getpid())")
        try! FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)
        for e in [2, 1] {
            engine = e
            print("TextKit \(e)")
            let parts: [(String, () -> Void)] = [("lines", { lines(dir, pictures) }),
                ("lineEnds", { lineEnds(dir) }),
                ("tabs", { tabs(dir) }),
                ("wraps", { wraps(dir, pictures) }),
                ("zoom", { zoom(dir) }),
                ("counts", { counts(dir) }),
                ("changedEnds", { changedEnds(dir) }),
                ("encodings", { encodings(dir) }),
                ("numbers", { numbers(dir) }),
                ("margins", { margins(dir) }),
                ("pairs", { pairs(dir, pictures) })]
            for (name, check) in parts where only == nil || only == name { check() }
        }
        Settings.store.setVolatileDomain(before, forName: UserDefaults.argumentDomain)
        try? FileManager.default.removeItem(at: dir)
        print(failures == 0 ? "TYPING OK" : "TYPING FAILED (\(failures))")
        exit(failures == 0 ? 0 : 1)
    }

    private struct Window {
        let doc: EditorDocument, c: EditorWindowController
        var tv: EditorTextView { c.parts.textView }
        var text: String { tv.string }
        /// The rectangle of a caret before a character, in the text view.
        func caret(_ at: Int) -> NSRect { tv.convert(tv.window!.convertFromScreen(tv.firstRect(forCharacterRange: NSRange(location: at, length: 0), actualRange: nil)), from: nil) }
        func at(_ s: String) -> Int { (text as NSString).range(of: s).location }
        func picture() -> NSBitmapImageRep {
            let rep = tv.bitmapImageRepForCachingDisplay(in: tv.visibleRect)!
            tv.cacheDisplay(in: tv.visibleRect, to: rep)
            return rep
        }
        func close() { doc.updateChangeCount(.changeCleared); doc.close() }
    }

    private static func open(_ dir: URL, _ name: String, _ text: String) -> Window {
        let url = dir.appendingPathComponent(name)
        try! Data(text.utf8).write(to: url)
        return openFile(url)
    }
    private static func openFile(_ url: URL) -> Window {
        let doc = try! EditorDocument(contentsOf: url, ofType: "Markdown and text")
        doc.makeWindowControllers()
        doc.controller!.window!.layoutIfNeeded()
        turn()
        return Window(doc: doc, c: doc.controller!)
    }

    /// A press on a line number, a drag and Shift; the last ones through the window's own events.
    private static func numbers(_ dir: URL) {
        set([:])
        let long = String(repeating: "word ", count: 60)
        let w = open(dir, "numbers-\(engine).md", "one\ntwo\n\(long)\n\nfive\r\nsix\n"), tv = w.tv, ruler = w.c.parts.scroll.verticalRulerView as! LineNumberRuler, ns = w.text as NSString
        func y(_ s: String) -> CGFloat { w.caret(w.at(s)).midY }
        func sel() -> String { tv.selectedRanges.count == 1 ? ns.substring(with: tv.selectedRange()) : "\(tv.selectedRanges)" }
        ruler.press(at: y("two")); check("a press on a line number selects its line, with its end", sel() == "two\n", sel())
        ruler.press(at: w.caret(NSMaxRange(ns.range(of: long)) - 2).midY); check("beside a later row of a wrapped line: the whole line", sel() == long + "\n", sel())
        ruler.drag(to: y("five")); check("a drag goes on over the lines, CRLF is one end", sel() == long + "\n\nfive\r\n", sel())
        ruler.drag(to: y("one")); check("... and to those above, with the line it began at", sel() == "one\ntwo\n" + long + "\n", sel())
        ruler.press(at: y("six"), extending: true); check("with Shift the selection goes on, from where it began", sel() == long + "\n\nfive\r\nsix\n", sel())
        ruler.press(at: -50); check("above the text it is the first line", sel() == "one\n", sel())
        ruler.press(at: tv.bounds.maxY + 50); check("below it the last, which is empty here", tv.selectedRange() == NSRange(location: ns.length, length: 0), "\(tv.selectedRange())")
        ruler.drag(to: y("six")); check("... and a drag up from it", sel() == "six\n", sel())
        tv.setSelectedRange(NSRange(location: w.at("wo\n"), length: 1))
        ruler.press(at: y("five"), extending: true); check("a selection made in the text goes on as whole lines", sel().hasPrefix("two\n") && sel().hasSuffix("five\r\n"), sel())
        ruler.press(at: y("five")); tv.insertText("x", replacementRange: NSRange(location: 0, length: 0)); let was = tv.selectedRange()
        ruler.drag(to: y("six")); check("a change of the text ends the drag", tv.selectedRange() == was, "\(tv.selectedRange())")
        // the real thing: down on "two", dragged to "five", let go; the window reads the events that wait
        let window = tv.window!
        func event(_ kind: NSEvent.EventType, _ height: CGFloat, _ flags: NSEvent.ModifierFlags = []) -> NSEvent {
            let at = NSPoint(x: ruler.convert(NSPoint(x: 4, y: 0), to: nil).x, y: tv.convert(NSPoint(x: 0, y: height), to: nil).y)
            return NSEvent.mouseEvent(with: kind, location: at, modifierFlags: flags, timestamp: ProcessInfo.processInfo.systemUptime, windowNumber: window.windowNumber, context: nil, eventNumber: 0, clickCount: 1, pressure: 1)!
        }
        // a posted event goes through the screen's coordinates, and the system may still have the window where it was before it was put in its place
        check("a posted event comes back with its place", PDFSmoke.wait(5) {
            let sent = event(.leftMouseDragged, y("five"))
            NSApp.postEvent(sent, atStart: false)
            return window.nextEvent(matching: [.leftMouseDragged]).map { abs($0.locationInWindow.y - sent.locationInWindow.y) < 1 } ?? false
        })
        NSApp.postEvent(event(.leftMouseDragged, y("five")), atStart: false); NSApp.postEvent(event(.leftMouseUp, y("five")), atStart: false)
        ruler.mouseDown(with: event(.leftMouseDown, y("two")))
        check("press, drag and release as the window sends them", tv.selectedRange() == NSRange(location: w.at("two"), length: w.at("six") - w.at("two")), "\(tv.selectedRange())")
        check("the keys go to the text then", window.firstResponder === tv)
        w.close()
    }

    /// The space beside the text, the line beside the numbers and their colour, all changed in an open window.
    private static func margins(_ dir: URL) {
        set([:])
        let w = open(dir, "margins-\(engine).md", "one\n" + String(repeating: "word ", count: 80) + "\nthree\n"), tv = w.tv, ruler = w.c.parts.scroll.verticalRulerView!
        func edge() -> NSColor {
            let rep = ruler.bitmapImageRepForCachingDisplay(in: ruler.bounds)!
            ruler.cacheDisplay(in: ruler.bounds, to: rep)
            return rep.colorAt(x: rep.pixelsWide - 1, y: rep.pixelsHigh / 2)!.usingColorSpace(.sRGB)!
        }
        /// Whether a number is drawn in pure red: no other colour here has red without green.
        func red() -> Bool {
            let rep = ruler.bitmapImageRepForCachingDisplay(in: ruler.bounds)!
            ruler.cacheDisplay(in: ruler.bounds, to: rep)
            for y in 0..<min(rep.pixelsHigh, 200) { for x in 0..<rep.pixelsWide { if let c = rep.colorAt(x: x, y: y)?.usingColorSpace(.sRGB), c.redComponent > 0.7, c.greenComponent < 0.4 { return true } } }
            return false
        }
        let left = w.caret(0).minX, wide = tv.textContainer!.size.width, bare = edge(), plain = red()
        set(["textInset": 25, "lineNumberSeparator": 1, "color.lineNumbers": "#FF0000,#FF0000"]); w.c.settingsChanged(); turn()
        check("the space beside the text follows its setting", w.caret(0).minX == left + 15 && tv.textContainer!.size.width == wide - 30, "\(left) \(w.caret(0).minX), \(wide) \(tv.textContainer!.size.width)")
        check("a line stands beside the numbers", edge() != bare, "\(bare) \(edge())")
        check("the numbers take a colour of their own", !plain && red())
        set([:]); w.c.settingsChanged(); turn()
        check("... and all of it back", w.caret(0).minX == left && tv.textContainer!.size.width == wide && edge() == bare && !red())
        w.close()
    }

    /// The marks at the caret: which places, whether they lie on their letters, and that they are drawn.
    private static func pairs(_ dir: URL, _ pictures: URL?) {
        set([:])
        let w = open(dir, "pairs-\(engine).md", "a (b [c] d) e\ncat cats cat\n**cat** 1)\n" + String(repeating: "a line\n", count: 400) + "the cat (\n"), tv = w.tv, marks = w.c.pairs!
        func select(_ at: Int, _ length: Int = 0) { tv.setSelectedRange(NSRange(location: at, length: length)); turn() }
        func places() -> [Int] { marks.ranges.map(\.location).sorted() }
        /// Every mark on the screen starts where its letter does, in the same line.
        func fits() -> Bool {
            !marks.boxes.isEmpty && marks.boxes.allSatisfy { box in
                let b = box.offsetBy(dx: marks.frame.minX, dy: marks.frame.minY)
                return marks.ranges.contains { let c = w.caret($0.location); return abs(c.minX - b.minX) < 1.5 && c.minY - 1 < b.midY && b.midY < c.maxY + 1 }
            }
        }
        /// The ground at the left edge of the first mark.
        func ground(_ box: NSRect) -> NSColor {
            let rep = w.picture(), scale = CGFloat(rep.pixelsWide) / tv.visibleRect.width
            return rep.colorAt(x: Int((box.minX + 1) * scale), y: Int((box.minY + 2) * scale))!.usingColorSpace(.sRGB)!
        }
        select(3)
        check("the caret after a bracket marks it and its partner", PDFSmoke.wait(3) { places() == [2, 10] && marks.boxes.count == 2 && fits() }, "\(marks.ranges) \(marks.boxes)")
        let first = marks.boxes[0], with = ground(first)
        select(1)
        check("... elsewhere nothing is marked", PDFSmoke.wait(3) { marks.ranges.isEmpty && marks.isHidden })
        check("... and the mark is drawn", ground(first) != with, "\(with)")
        select(3); _ = PDFSmoke.wait(3) { !marks.ranges.isEmpty }
        select(w.at("1)") + 2)
        check("a bracket without a partner is not marked", PDFSmoke.wait(3) { marks.ranges.isEmpty })
        let cat = w.at("cat"), others = [w.at("cats cat") + 5, w.at("**cat") + 2]
        select(cat, 3)
        check("a selected word marks its other places on the screen", PDFSmoke.wait(3) { places() == others && fits() }, "\(marks.ranges)")
        if let pictures { try? w.picture().representation(using: .png, properties: [:])?.write(to: pictures.appendingPathComponent("pairs-\(engine).png")) }
        tv.scrollToEndOfDocument(nil); turn(); turn()
        check("... and after scrolling those there", PDFSmoke.wait(3) { places() == [w.at("the cat") + 4] && fits() }, "\(marks.ranges) \(marks.boxes)")
        tv.scrollToBeginningOfDocument(nil); turn(); turn()
        select(w.at("e\ncat") + 1)
        tv.insertText("(x)", replacementRange: tv.selectedRange()); turn()
        check("a bracket that is typed marks its partner at once", PDFSmoke.wait(3) { places() == [13, 15] && fits() }, "\(marks.ranges)")
        tv.undoManager?.undo(); turn()
        set(["markBrackets": 0, "markSameWords": 0]); w.c.settingsChanged(); turn()
        select(3); let none = PDFSmoke.wait(3) { marks.ranges.isEmpty }
        select(cat, 3)
        check("both can be turned off", none && PDFSmoke.wait(3) { marks.ranges.isEmpty })
        set([:]); w.c.settingsChanged(); turn()
        check("... and on", PDFSmoke.wait(3) { places() == others })
        w.close()
        let long = open(dir, "pairs-long-\(engine).md", "(" + String(repeating: "a line of text\n", count: 300_000))
        let began = Date()
        for i in 0..<20 { long.tv.setSelectedRange(NSRange(location: i % 2, length: 0)); turn() }
        print("     300,000 lines: a bracket without a partner \(String(format: "%.1f", (Date().timeIntervalSince(began) / 20 - 0.02) * 1000)) ms")
        long.close()
    }

    /// Zoom In and Out in one window: the size of its text, and that the place one looks at stays.
    private static func zoom(_ dir: URL) {
        set([:])
        let lines = (1...400).map { "line \($0) " + String(repeating: "and more ", count: $0 % 30) }.joined(separator: "\n")
        let w = open(dir, "zoom-\(engine).md", lines), other = open(dir, "zoom-other-\(engine).md", "one"), tv = w.tv, clip = w.c.parts.scroll.contentView
        w.c.goTo(line: 200); turn()
        let caret = tv.selectedRange().location, high = w.caret(caret).height, from = w.caret(caret).minY - tv.visibleRect.minY
        w.c.zoomIn(nil); w.c.zoomIn(nil); w.c.zoomIn(nil); turn()
        check("Zoom In: the text of this window is 3 points larger", tv.font?.pointSize == 16 && w.caret(caret).height > high && other.tv.font?.pointSize == 13, "\(tv.font?.pointSize ?? 0)")
        check("the caret's row stays where it is", abs(w.caret(caret).minY - tv.visibleRect.minY - from) < 2, "\(w.caret(caret).minY - tv.visibleRect.minY), was \(from)")
        w.c.settingsChanged(); turn()
        check("another setting leaves the size, and the row where it is", tv.font?.pointSize == 16 && abs(w.caret(caret).minY - tv.visibleRect.minY - from) < 2, "\(w.caret(caret).minY - tv.visibleRect.minY)")
        w.c.actualSize(nil); turn()
        check("Actual Size: the setting's again", tv.font?.pointSize == 13 && abs(w.caret(caret).minY - tv.visibleRect.minY - from) < 2, "\(tv.font?.pointSize ?? 0), \(w.caret(caret).minY - tv.visibleRect.minY)")
        tv.scrollRangeToVisible(NSRange(location: w.at("line 90 "), length: 0)); turn()
        for _ in 0..<2 { clip.scroll(to: NSPoint(x: clip.bounds.minX, y: w.caret(w.at("line 90 ")).minY)); _ = w.picture(); turn() }      // drawn, as on the screen: the rows have their real heights then
        w.c.zoomOut(nil); _ = w.picture(); w.c.zoomOut(nil); _ = w.picture(); turn()
        let top = w.caret(w.at("line 90 ")).minY - tv.visibleRect.minY
        check("with the caret out of sight the first row stays", tv.font?.pointSize == 11 && abs(top) < 3, "\(top)")
        for _ in 0..<20 { w.c.zoomOut(nil) }
        let app = AppDelegate()
        app.buildMenus(); app.showCommands(for: "text")
        let view = NSApp.mainMenu?.items.compactMap(\.submenu).first { $0.items.contains { $0.action == #selector(EditorWindowController.zoomIn(_:)) } }
        view?.items.filter { $0.action == #selector(EditorWindowController.zoomIn(_:)) }.forEach { $0.target = other.c }
        for (sign, more) in [("=", []), ("+", .shift), ("+", [])] as [(String, NSEvent.ModifierFlags)] {
            if let e = NSEvent.keyEvent(with: .keyDown, location: .zero, modifierFlags: more.union(.command), timestamp: 0, windowNumber: 0, context: nil, characters: sign, charactersIgnoringModifiers: sign, isARepeat: false, keyCode: 24) { _ = NSApp.mainMenu?.performKeyEquivalent(with: e) }
        }
        check("the = key with Command, with Shift and as a + of its own", other.tv.font?.pointSize == 16, "\(other.tv.font?.pointSize ?? 0)")
        check("never smaller than one point", tv.font?.pointSize == 1, "\(tv.font?.pointSize ?? 0)")
        w.close(); other.close()
        let big = open(dir, "zoom-big-\(engine).md", String(repeating: "a line of text that is not very long\n", count: 300_000)), began = Date()
        big.c.zoomIn(nil); turn()
        let took = Date().timeIntervalSince(began)
        print(String(format: "     300,000 lines: Zoom In %.2f s", took))
        big.close()
    }

    /// The numbers of the status bar: after typing, deleting, jumping and selecting at random they are those of a count from the start.
    private static func counts(_ dir: URL) {
        let one = "# A heading\n\nSome *words*, 3.14 and an e\u{301}clair 😀 here.\n- жаңа сөз 👍🏽\n"
        for (name, end, slice) in [("LF", "\n", 1_000_000), ("LF in steps", "\n", 1000), ("CRLF in steps", "\r\n", 1000)] {
            set(["statusSliceChars": slice, "statusDelayMs": 0])
            let w = open(dir, "counts-\(engine)-\(name).md", String(repeating: one, count: 80).replacingOccurrences(of: "\n", with: end)), tv = w.tv, stats = w.c.stats!
            var seed: UInt64 = 11, wrong: [String] = []
            func random(_ n: Int) -> Int { seed = seed &* 6364136223846793005 &+ 1442695040888963407; return Int(seed >> 33) % max(n, 1) }
            func whole(_ at: Int) -> Int { let ns = tv.string as NSString; return at >= ns.length ? ns.length : ns.rangeOfComposedCharacterSequence(at: at).location - (at > 0 && ns.character(at: at) == 10 && ns.character(at: at - 1) == 13 ? 1 : 0) }
            for turnNumber in 0..<250 {
                let length = (tv.string as NSString).length, at = whole(random(length + 1))
                switch random(6) {
                case 0: tv.setSelectedRange(NSRange(location: at, length: 0))
                case 1: tv.setSelectedRange(NSRange(location: at, length: whole(min(length, at + random(random(4) == 0 ? 3000 : 60))) - at))
                case 2: tv.insertText("word 😀\(end)", replacementRange: tv.selectedRange())
                case 3: tv.insertText("x", replacementRange: tv.selectedRange())
                case 4: tv.deleteBackward(nil)
                default: tv.textStorage?.replaceCharacters(in: NSRange(location: at, length: whole(min(length, at + random(40))) - at), with: "new\(end)")       // not at the caret
                }
                let ns = tv.string as NSString, sel = tv.selectedRange(), all = Counts.of(ns), before = Counts.of(ns, NSRange(location: 0, length: sel.location)), part = Counts.of(ns, sel)
                let start = ns.range(of: "\n", options: .backwards, range: NSRange(location: 0, length: sel.location)), line = start.location == NSNotFound ? 0 : start.location + 1
                let want: [Int?] = [all.breaks + 1, all.words, all.characters, before.breaks + 1, before.characters, Counts.of(ns, NSRange(location: line, length: sel.location - line)).characters + 1]
                    + (sel.length > 0 ? [part.breaks + (ns.character(at: NSMaxRange(sel) - 1) == 10 ? 0 : 1), part.words, part.characters] : [nil, nil, nil])
                var got: [Int?] = []
                let until = Date().addingTimeInterval(1)
                repeat {
                    RunLoop.current.run(until: Date().addingTimeInterval(0.001))
                    got = [stats.whole?.lines, stats.whole?.words, stats.whole?.characters, stats.caretLine, stats.before, stats.column, stats.selected?.lines, stats.selected?.words, stats.selected?.characters]
                } while (got != want || stats.lines == nil) && Date() < until && wrong.count < 3
                if got != want { wrong.append("\(turnNumber): \(got) not \(want)") }
            }
            check("status bar, \(name): 250 random edits and places", wrong.isEmpty, wrong.first ?? "")
            w.close()
        }
        set([:])
        let w = open(dir, "said-\(engine).md", "one 😀 two\nthree\n")
        w.tv.setSelectedRange(NSRange(location: 7, length: 4)); turn()
        check("what the bar says", w.c.statusBar.texts.left == "Lines: 3 (1)   Characters: 16 (4)   Words: 3 (1)   Location: 6   Line: 1   Column: 7", w.c.statusBar.texts.left)
        w.close()
    }

    /// The line ending in the status bar: a click gives every line the one that is chosen, in one undo step, and the caret stays on its character.
    private static func changedEnds(_ dir: URL) {
        set([:])
        let plain = "one\ntwo\n\nthree 😀\nfour"
        for (from, start) in [("LF", "\n"), ("CRLF", "\r\n"), ("CR", "\r")] {
            for (to, end) in [("LF", "\n"), ("CRLF", "\r\n"), ("CR", "\r")] {
                let was = plain.replacingOccurrences(of: "\n", with: start), w = open(dir, "ends-\(engine)-\(from)-\(to).md", was), tv = w.tv, name = "line ends \(from) to \(to)"
                tv.setSelectedRange((was as NSString).range(of: "wo\(start)\(start)thr"))
                func choose(_ name: String) { if let i = w.c.statusBar.lineEndMenu().items.first(where: { $0.representedObject as? String == name }) { w.c.changeLineEnds(i) } }
                func said() -> String { w.c.statusBar.texts.right.components(separatedBy: "   ").last ?? "" }
                check("\(name): the bar says how the file is", said() == from && w.c.statusBar.lineEndMenu().items.filter { $0.state == .on }.map { $0.representedObject as? String } == [from], said())
                choose(to); turn()
                let wanted = plain.replacingOccurrences(of: "\n", with: end), picked = (tv.string as NSString).substring(with: tv.selectedRange())
                check("\(name): the text, the bar, the selection and the lines", tv.string == wanted && said() == to && picked == "wo\(end)\(end)thr" && w.c.stats.lines == 5 && w.c.stats.caretLine == 2, "\(said()) \(picked.debugDescription) \(w.c.stats.lines ?? 0) \(w.c.stats.caretLine ?? 0)")
                tv.setSelectedRange(NSRange(location: (wanted as NSString).length, length: 0)); tv.insertNewline(nil)
                check("\(name): Return puts in the same", tv.string == wanted + end)
                turn(); tv.undoManager?.undo(); turn()
                if from != to { tv.undoManager?.undo(); turn() }
                check("\(name): one undo step takes it back", tv.string == was && said() == from && w.c.stats.lines == 5, "\(said()) \(tv.string.debugDescription)")
                if from != to { tv.undoManager?.redo(); turn(); check("\(name): Redo", tv.string == wanted && said() == to, said()) }
                w.close()
            }
        }
        let w = open(dir, "mixed-\(engine).md", "one\r\ntwo\nthree\r\n")
        check("a file with two kinds of line ends says so", w.c.statusBar.texts.right.hasSuffix("CRLF + LF"), w.c.statusBar.texts.right)
        if let i = w.c.statusBar.lineEndMenu().items.first(where: { $0.representedObject as? String == "CRLF" }) { w.c.changeLineEnds(i) }
        turn()
        check("... and one choice makes them one", w.tv.string == "one\r\ntwo\r\nthree\r\n" && w.c.statusBar.texts.right.hasSuffix(" CRLF"), w.c.statusBar.texts.right)
        w.tv.setSelectedRange(NSRange(location: 3, length: 0)); w.tv.deleteToEndOfParagraph(nil)
        check("Control-K at the end of a CRLF line takes the line end", w.tv.string == "onetwo\r\nthree\r\n", w.tv.string.debugDescription)
        w.tv.deleteToEndOfParagraph(nil)
        check("... and inside a line the rest of it", w.tv.string == "one\r\nthree\r\n", w.tv.string.debugDescription)
        check("a click on the line asks where to go", w.c.statusBar.press("statusLine") && w.c.window?.attachedSheet != nil)
        if let sheet = w.c.window?.attachedSheet { w.c.window?.endSheet(sheet, returnCode: .cancel) }
        w.close()
        let big = open(dir, "ends-big-\(engine).md", String(repeating: "a line of text that is not very long\n", count: 300_000)), began = Date()
        if let i = big.c.statusBar.lineEndMenu().items.first(where: { $0.representedObject as? String == "CRLF" }) { big.c.changeLineEnds(i) }
        print(String(format: "     300,000 lines: other line ends %.2f s", Date().timeIntervalSince(began)))
        big.close()
    }

    /// The encoding in the status bar: a BOM, and a file that is not UTF-8 read in another encoding and converted.
    private static func encodings(_ dir: URL) {
        set([:])
        EditorDocument.quietErrors = true
        let bom = Data([0xef, 0xbb, 0xbf])
        func file(_ name: String, _ bytes: Data) -> (w: Window, url: URL) {
            let url = dir.appendingPathComponent("enc-\(engine)-\(name)"); try! bytes.write(to: url)
            return (openFile(url), url)
        }
        func bytes(_ f: (w: Window, url: URL)) -> Data { (try? Data(contentsOf: f.url)) ?? Data() }
        func menu(_ f: (w: Window, url: URL)) -> NSMenu { f.w.c.statusBar.encodingMenu?() ?? NSMenu() }
        func choose(_ f: (w: Window, url: URL), _ title: String) -> Bool { guard let i = menu(f).items.first(where: { $0.title == title }) else { return false }; f.w.doc.chooseEncoding(i); turn(); return true }
        func save(_ f: (w: Window, url: URL)) -> Error? {
            var e: Error?, done = false
            f.w.doc.save(to: f.url, ofType: f.w.doc.fileType ?? "", for: .saveOperation) { e = $0; done = true }
            while !done { turn() }
            return e
        }
        func said(_ f: (w: Window, url: URL)) -> String { f.w.c.statusBar.texts.right }

        let plain = Data("# Süß 😀\r\ntext\r\n".utf8), a = file("bom.md", plain)
        check("the encoding's menu ticks UTF-8", menu(a).items.map(\.title) == ["UTF-8", "UTF-8 with BOM"] && menu(a).items.map(\.state) == [.on, .off])
        check("a BOM: the bar says it, and there is something to save", choose(a, "UTF-8 with BOM") && said(a).contains("(UTF-8) with BOM") && a.w.doc.isDocumentEdited, said(a))
        check("... it is written, and nothing else changes", save(a) == nil && bytes(a) == bom + plain && !a.w.doc.isDocumentEdited)
        a.w.tv.undoManager?.undo(); turn()
        check("... Undo takes it away again", !said(a).contains("BOM") && a.w.doc.isDocumentEdited && save(a) == nil && bytes(a) == plain, said(a))
        a.w.tv.undoManager?.redo(); turn()
        check("... and Redo brings it back", said(a).contains("BOM") && a.w.doc.isDocumentEdited)
        try! Data("# Süß 😀\r\ntext\r\nmore\r\n".utf8).write(to: a.url); a.w.doc.diskChanged(asked: true)
        check("... another program's change does not undo a choice that is not saved yet", said(a).contains("BOM") && a.w.tv.string.hasSuffix("more\r\n") && a.w.doc.isDocumentEdited)
        a.w.close()

        let russian = "# Отчёт\r\nтекст\r\n", cp1251 = String.Encoding(rawValue: CFStringConvertEncodingToNSStringEncoding(CFStringEncoding(CFStringEncodings.windowsCyrillic.rawValue)))
        let old = russian.data(using: cp1251)!, b = file("cp1251.md", old), name = encodingDisplayName(cp1251)
        check("a file in another encoding: read-only, with its own menu", !b.w.tv.isEditable && menu(b).items.first?.title == "Read As" && menu(b).items.suffix(2).map(\.title) == ["Convert to UTF-8", "Convert to UTF-8 with BOM"] && menu(b).items.contains { $0.title == name }, menu(b).items.map(\.title).joined(separator: "|"))
        check("... read as what it is", choose(b, name) && b.w.tv.string == russian && !b.w.tv.isEditable && !b.w.doc.isDocumentEdited && said(b).contains(name) && said(b).hasSuffix("CRLF") && b.w.c.stats.lines == 3, said(b))
        check("... which changes nothing of the file", save(b) != nil && bytes(b) == old)
        check("... one that cannot be is refused", { b.w.doc.chooseEncoding({ let i = NSMenuItem(); i.representedObject = EditorDocument.EncodingChoice.readAs(.ascii); return i }()); return b.w.tv.string == russian && b.w.doc.lastReloadError != nil }())
        b.w.doc.diskChanged(asked: true)
        try! (russian + "ещё\r\n").data(using: cp1251)!.write(to: b.url); b.w.doc.diskChanged(asked: true)
        check("... the choice holds when another program changes the file", b.w.tv.string == russian + "ещё\r\n", b.w.tv.string)
        check("converted: it can be edited, and is written as UTF-8", choose(b, "Convert to UTF-8") && b.w.tv.isEditable && b.w.doc.isDocumentEdited && save(b) == nil && bytes(b) == Data((russian + "ещё\r\n").utf8) && said(b).contains("Unicode (UTF-8)   "), said(b))
        b.w.tv.setSelectedRange(NSRange(location: 0, length: 0)); b.w.tv.insertText("x", replacementRange: b.w.tv.selectedRange()); turn()
        b.w.tv.undoManager?.undo(); turn(); b.w.tv.undoManager?.undo(); turn()
        check("... Undo brings the file's own bytes back", !b.w.tv.isEditable && b.w.doc.isDocumentEdited && save(b) == nil && bytes(b) == (russian + "ещё\r\n").data(using: cp1251)! && !b.w.doc.isDocumentEdited, said(b))
        b.w.close()

        let c = file("utf16.md", Data([0xff, 0xfe]) + "# Ünï\ntext\n".data(using: .utf16LittleEndian)!)
        check("a file that starts as UTF-16 does is read as that", c.w.tv.string == "# Ünï\ntext\n" && !c.w.tv.isEditable && c.w.c.stats.lines == 3 && said(c).hasSuffix("LF") && !said(c).hasSuffix("CRLF"), said(c))
        c.w.close()
        set(["encodings": "koi8-r, no-such-thing"])
        let d = file("koi.md", "да".data(using: String.Encoding(rawValue: CFStringConvertEncodingToNSStringEncoding(CFStringConvertIANACharSetNameToEncoding("koi8-r" as CFString))))!)
        check("the setting says which are offered", menu(d).items.map(\.title).prefix(3) == ["Read As", encodingDisplayName(.isoLatin1), encodingDisplayName(EditorDocument.readable[0])] && EditorDocument.readable.count == 1, menu(d).items.map(\.title).joined(separator: "|"))
        d.w.close()
        set([:])
    }

    /// What is put into a file with Windows (or old Mac) line ends has them too.
    private static func lineEnds(_ dir: URL) {
        set([:])
        let board = NSPasteboard(name: NSPasteboard.Name("colophon-smoke-typing-\(getpid())"))        // never the user's own
        defer { board.releaseGlobally() }
        for (name, end) in [("CRLF", "\r\n"), ("CR", "\r"), ("LF", "\n")] {
            let w = open(dir, "ends-\(name)-\(engine).md", "one\(end)two\(end)"), tv = w.tv
            tv.setSelectedRange(NSRange(location: 3, length: 0))
            tv.insertNewline(nil); turn()
            check("\(name): Return", w.text == "one\(end)\(end)two\(end)" && tv.selectedRange().location == 3 + end.utf16.count, "\(w.text.debugDescription) \(tv.selectedRange())")
            board.clearContents(); board.setString("a\nb\r\nc", forType: .string)
            _ = tv.readSelection(from: board, type: .string); turn()
            check("\(name): pasted lines", w.text == "one\(end)a\(end)b\(end)c\(end)two\(end)", w.text.debugDescription)
            let two = 3 + end.utf16.count                                  // where the second line starts, which is "a"
            for (answer, want) in [("2", two), ("2:2", two + 1), ("2:9", two + 1), ("-1", tv.string.utf16.count)] {
                guard let place = Places.read(answer, lines: w.c.stats.lines ?? 0) else { check("\(name): Go to Line \(answer)", false, "not read"); continue }
                w.c.goTo(line: place.line, column: place.column)
                check("\(name): Go to Line \(answer)", tv.selectedRange() == NSRange(location: want, length: 0), "\(tv.selectedRange()), wanted \(want)")
            }
            tv.undoManager?.undo(); turn()
            check("\(name): one undo takes the paste back", w.text == "one\(end)\(end)two\(end)" || w.text == "one\(end)two\(end)", w.text.debugDescription)
            w.close()
        }
        let n = open(dir, "none-\(engine).md", "one")
        n.tv.setSelectedRange(NSRange(location: 3, length: 0)); n.tv.insertNewline(nil); turn()
        check("a file of one line gets the Mac's", n.text == "one\n", n.text.debugDescription)
        n.close()
    }

    /// Tab, Shift+Tab, Backspace and Return in the window (what each does to the text: tests/fixtures/insert-cases.json), and where a tab character ends.
    private static func tabs(_ dir: URL) {
        set([:])
        let w = open(dir, "tabs-\(engine).md", "- one\n  - two\n\tx\nab\tx\nabcd\tx\n"), tv = w.tv, space = (" " as NSString).size(withAttributes: [.font: tv.font!]).width
        func stops() -> [CGFloat] { ["\tx", "ab\tx", "abcd\tx"].map { let line = w.at("\n" + $0) + 1; return ((w.caret(line + ($0 as NSString).length - 1).minX - w.caret(line).minX) / space * 100).rounded() / 100 } }
        check("a tab character ends at a multiple of four characters", stops() == [4, 4, 8], "\(stops())")
        set(["tabWidth": 3]); w.c.settingsChanged(); turn()
        check("... of three, when the setting says so in an open window", stops() == [3, 3, 6], "\(stops())")
        set(["fontSize": 20]); w.c.settingsChanged(); turn()
        let wide = (" " as NSString).size(withAttributes: [.font: tv.font!]).width
        check("... and with a bigger font", abs(w.caret(w.at("\tx") + 1).minX - w.caret(w.at("\tx")).minX - 4 * wide) < 0.05)
        set([:]); w.c.settingsChanged(); turn()

        func at(_ i: Int, _ length: Int = 0) { tv.setSelectedRange(NSRange(location: i, length: length)) }
        at(w.at("two") + 3)
        tv.insertNewline(nil); turn()
        check("Return starts as far in", w.text.hasPrefix("- one\n  - two\n  \n\tx") && tv.selectedRange().location == w.at("\n\tx"), w.text.debugDescription)
        tv.insertNewline(nil); turn()
        check("... and leaves no space in the empty line", w.text.hasPrefix("- one\n  - two\n\n  \n\tx"), w.text.debugDescription)
        tv.deleteBackward(nil); turn()
        check("Backspace takes the space at once", w.text.hasPrefix("- one\n  - two\n\n\n\tx"), w.text.debugDescription)
        tv.insertTab(nil); turn()
        check("Tab puts in four spaces", w.text.hasPrefix("- one\n  - two\n\n    \n\tx") && tv.selectedRange().length == 0, w.text.debugDescription)
        tv.insertBacktab(nil); turn()
        check("Shift+Tab takes them away", w.text.hasPrefix("- one\n  - two\n\n\n\tx"), w.text.debugDescription)
        at(0, w.at("two") + 3)
        tv.insertTab(nil); turn()
        check("Tab over two lines moves them, and they stay selected", w.text.hasPrefix("    - one\n      - two\n\n") && tv.selectedRange() == NSRange(location: 0, length: w.at("two") + 3), "\(w.text.debugDescription) \(tv.selectedRange())")
        tv.undoManager?.undo(); turn()
        check("one undo moves them back", w.text.hasPrefix("- one\n  - two\n\n"), w.text.debugDescription)
        at(1); tv.insertNewline(nil); turn()
        check("Return within a line", w.text.hasPrefix("-\n one\n"), w.text.debugDescription)
        set(["tabSpaces": 0]); at(0); tv.insertTab(nil); turn()
        check("a tab character, when the setting says so", w.text.hasPrefix("\t-\n"), w.text.debugDescription)
        w.close()
        set([:])
        let old = open(dir, "old-\(engine).md", "one\r  two\r")
        old.tv.setSelectedRange(NSRange(location: 9, length: 0)); old.tv.insertNewline(nil); old.tv.insertTab(nil); turn()
        check("a file of the old Mac: Return starts as far in, Tab is a tab character", old.text == "one\r  two\r  \t\r", old.text.debugDescription)
        old.close()
    }

    /// Where the second row of a wrapped line starts.
    private static func wraps(_ dir: URL, _ pictures: URL?) {
        set([:])
        let words = String(repeating: "that goes on ", count: 30), deep = String(repeating: " ", count: 200)
        let w = open(dir, "wraps-\(engine).md", "plain \(words)\n    - four \(words)\n\t  six \(words)\n\(deep)deep \(words)\n    \n"), tv = w.tv
        let space = (" " as NSString).size(withAttributes: [.font: tv.font!]).width, edge = w.caret(0).minX
        /// How many characters in the second row of the line with this word starts.
        func second(_ word: String) -> CGFloat {
            var at = w.at(word)
            let top = w.caret(at).minY
            while abs(w.caret(at).minY - top) < 2 { at += 1 }
            return ((w.caret(at).minX - edge) / space * 100).rounded() / 100
        }
        func rows() -> [CGFloat] { ["plain", "- four", "six", "deep"].map(second) }
        let half = (tv.textContainer!.size.width - 2 * tv.textContainer!.lineFragmentPadding) / space / 2
        if engine == 1 { check("the older engine wraps at the left edge, as the setting says", rows().allSatisfy { $0 == 0 }, "\(rows())"); w.close(); return }
        let width = tv.textContainer!.size.width
        w.c.settingsChanged(); turn()
        check("a change of the settings leaves the lines as wide as they were", tv.textContainer!.size.width == width, "\(width) \(tv.textContainer!.size.width)")
        check("wrapped lines go on as far in as they start: 0, 4, a tab and 2", Array(rows().prefix(3)) == [0, 4, 6], "\(rows())")
        check("... and by half the width at most", abs(rows()[3] - half) < 0.1, "\(rows()[3]) of \(half)")
        if let pictures { try? w.picture().representation(using: .png, properties: [:])?.write(to: pictures.appendingPathComponent("wraps.png")) }
        let frame = w.c.window!.frame
        w.c.window!.setFrame(NSRect(x: frame.minX, y: frame.minY, width: frame.width * 0.7, height: frame.height), display: false); turn()
        let less = (tv.textContainer!.size.width - 2 * tv.textContainer!.lineFragmentPadding) / space / 2
        check("a narrower window: half of its width", less < half - 5 && abs(rows()[3] - less) < 0.1 && Array(rows().prefix(3)) == [0, 4, 6], "\(rows()) half \(less)")
        tv.insertText("  ", replacementRange: NSRange(location: 0, length: 0)); turn()
        check("two spaces typed at the start of a line move its other rows", second("plain") == 2, "\(second("plain"))")
        tv.undoManager?.undo(); turn()
        check("... and undo moves them back", second("plain") == 0, "\(second("plain"))")
        set(["wrapIndent": 0]); w.c.settingsChanged(); turn()
        check("0: every row starts at the left edge", rows().allSatisfy { $0 == 0 }, "\(rows())")
        set(["wrapIndent": 10]); w.c.settingsChanged(); turn()
        check("10 per cent at most", second("- four") == 4 && abs(rows()[3] - less / 5) < 0.1, "\(rows()) of \(less * 2)")
        let narrow = tv.textContainer!.size.width
        set(["wrapLines": 0]); w.c.settingsChanged(); turn()
        // AppKit gives no height for a place outside the window, so three are looked at, each scrolled to
        let one = [w.at("- four"), w.at("- four") + 200, w.at("- four") + 380].map { at -> NSRect in tv.scrollRangeToVisible(NSRange(location: at, length: 0)); turn(); return w.caret(at) }
        check("without wrapping a line is one row", one.allSatisfy { abs($0.minY - one[0].minY) < 1 } && one[2].minX > one[0].minX + 379 * space, "\(one)")
        tv.scrollRangeToVisible(NSRange(location: 0, length: 0))
        set([:]); w.c.settingsChanged(); turn()
        check("wrapped again, the lines are as wide as before", abs(tv.textContainer!.size.width - narrow) < 1, "\(tv.textContainer!.size.width), \(narrow) before")
        check("... and the rows go in again", Array(rows().prefix(3)) == [0, 4, 6], "\(rows())")
        w.close()
        // a big file full of deep lines: a new width of the window reaches all of them
        let many = (0..<300_000).map { String(repeating: " ", count: $0 % 90) + "line \($0) with words enough to fill the width of the window and to go on in a second row of it" }.joined(separator: "\n") + "\n"
        let b = open(dir, "deep.md", many), size = b.c.window!.frame
        b.tv.scrollRangeToVisible(NSRange(location: (many as NSString).length / 2, length: 0)); _ = b.picture()
        let began = Date()
        for i in 1...10 { b.c.window!.setFrame(NSRect(x: size.minX, y: size.minY, width: size.width - CGFloat(i * 12), height: size.height), display: false); _ = b.picture() }
        let took = Date().timeIntervalSince(began) / 10
        print(String(format: "     300,000 deep lines: a new width %.0f ms", took * 1000))
        check("a new width stays quick in a big file", took < 0.3, "\(took)")
        b.close()
    }

    /// The highest and lowest row with ink between two heights of the text view, in its own points.
    private static func ink(_ w: Window, _ rep: NSBitmapImageRep, _ top: CGFloat, _ bottom: CGFloat) -> (top: CGFloat, bottom: CGFloat)? {
        let scale = CGFloat(rep.pixelsHigh) / w.tv.visibleRect.height, y0 = w.tv.visibleRect.minY, paper = rep.colorAt(x: rep.pixelsWide - 4, y: 2)!.brightnessComponent
        var found: (Int, Int)?
        for y in max(0, Int((top - y0) * scale))..<min(rep.pixelsHigh, Int((bottom - y0) * scale)) {
            for x in 0..<min(rep.pixelsWide, Int(200 * scale)) where abs(rep.colorAt(x: x, y: y)!.brightnessComponent - paper) > 0.3 { found = (found?.0 ?? y, y + 1); break }
        }
        return found.map { (y0 + CGFloat($0.0) / scale, y0 + CGFloat($0.1) / scale) }
    }

    private static func lines(_ dir: URL, _ pictures: URL?) {
        set([:])
        let text = "xxx\n    - an item " + String(repeating: "that goes on ", count: 30) + "\n\nxxx 😀 and 漢字\nxxx\n"
        let w = open(dir, "lines\(engine).md", text), font = w.tv.font!, own = NSLayoutManager().defaultLineHeight(for: font), wanted = (own * 1.3).rounded()
        func heights() -> [CGFloat] { [0, w.at("- an"), w.at("\n\nxxx") + 1, w.at("xxx 😀"), w.at("漢"), w.at("xxx\n\n") < 0 ? (w.text as NSString).length - 2 : 0, (w.text as NSString).length].map { w.caret($0).height } }
        func rows() -> [CGFloat] { let r = [w.at("xxx 😀"), (w.text as NSString).length - 2, (w.text as NSString).length].map { w.caret($0).minY }; return zip(r, r.dropFirst()).map { $1 - $0 } }
        check("every line has 1.3 times the font's height: text, a wrapped line, an empty one, an emoji, the empty last one", heights().allSatisfy { abs($0 - wanted) < 0.6 }, "\(heights()) wanted \(wanted)")
        check("... and stands that much under the one before it", rows().allSatisfy { abs($0 - wanted) < 0.6 }, "\(rows())")
        func stands() -> String {
            let rep = w.picture(), numbers = w.c.ruler.visibleRows()
            var wrong: [String] = []
            for line in ["xxx\n    ", "xxx 😀"] {
                let at = w.at(line), box = w.caret(at)
                guard let i = ink(w, rep, box.minY, line.hasSuffix("😀") ? box.maxY : box.maxY), let number = numbers.first(where: { $0.location == at }) else { wrong.append("nothing at \(at)"); continue }
                if line.hasPrefix("xxx\n") {
                    if abs(i.bottom - number.baseline) > 1.01 { wrong.append("letters end at \(i.bottom), the number at \(number.baseline)") }
                    // the letters' own box, from the top of the font to its lowest point, has as much room above as below
                    let above = i.bottom - NSLayoutManager().defaultBaselineOffset(for: font) - box.minY, below = box.maxY - (above + box.minY + own)
                    if Settings.number("lineHeight") > 0, abs(above - below) > 1.51 { wrong.append("\(above) above and \(below) below") }
                }
            }
            return wrong.joined(separator: "; ")
        }
        check("the letters stand in the middle of the line, and the line number beside them", stands().isEmpty, stands())
        if let pictures { try? w.picture().representation(using: .png, properties: [:])?.write(to: pictures.appendingPathComponent("lines-\(engine).png")) }
        for (factor, height) in [(2.0, (own * 2).rounded()), (1.0, own)] {
            set(["lineHeight": factor]); w.c.settingsChanged(); turn()
            check("the setting changed to \(factor): an open window follows", heights().allSatisfy { abs($0 - height) < 0.6 } && stands().isEmpty, "\(heights()) \(stands())")
        }
        set(["lineHeight": 0]); w.c.settingsChanged(); turn()
        check("0 leaves each line as high as its letters", abs(w.caret(0).height - own) < 1.1 && stands().isEmpty, "\(w.caret(0).height) \(stands())")
        set(["fontSize": 20]); w.c.settingsChanged(); turn()
        let big = (NSLayoutManager().defaultLineHeight(for: w.tv.font!) * 1.3).rounded()
        check("a bigger font makes higher lines", heights().allSatisfy { abs($0 - big) < 0.6 }, "\(heights()) wanted \(big)")
        set([:]); w.c.settingsChanged(); turn()
        w.tv.insertText("typed\n", replacementRange: NSRange(location: 0, length: 0)); turn()
        w.tv.setSelectedRange(NSRange(location: 0, length: (w.text as NSString).length))
        w.tv.insertText("", replacementRange: w.tv.selectedRange()); turn()
        check("an empty text has the height for its caret", abs(w.caret(0).height - wanted) < 0.6, "\(w.caret(0).height)")
        w.tv.undoManager?.undo(); turn()
        check("undo brings the lines back at their height", heights().allSatisfy { abs($0 - wanted) < 0.6 }, "\(heights())")
        w.close()
        // a big file: opened, its end shown, typed into
        let many = (0..<300_000).map { "\(String(repeating: " ", count: $0 % 7))line \($0) with words enough to fill the width of the window and to go on in a second row of it, for some at least" }.joined(separator: "\n") + "\n"
        var began = Date()
        func took() -> Double { defer { began = Date() }; return Date().timeIntervalSince(began) }
        let b = open(dir, "big\(engine).md", many), opened = took(), end = (many as NSString).length
        b.tv.scrollRangeToVisible(NSRange(location: end, length: 0)); b.tv.setSelectedRange(NSRange(location: end, length: 0)); _ = b.picture(); let there = took()
        for _ in 0..<20 { b.tv.insertText("x", replacementRange: NSRange(location: NSNotFound, length: 0)); _ = b.caret(end) }
        let typed = took() / 20
        print(String(format: "     300,000 lines: open %.2f s, to the end %.2f s, a key %.1f ms", opened, there, typed * 1000))
        check("a big file stays quick", there < 5 && typed < 0.2, "\(there) \(typed)")
        b.close()
    }
}
