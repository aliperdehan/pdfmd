import Cocoa

/// `pdfmdedit --smoke-outside [--png DIR]`: a file that another program changes while it is open in an editor window (never shown), in both text engines: what is taken and marked, where
/// the signs and cards are, Put Back, Keep, Use This and Keep Mine, undo, saving at the same time, closing. The merge itself has its own cases (`--smoke-merge`).
enum OutsideSmoke {
    private static var failures = 0
    private static func check(_ name: String, _ ok: Bool, _ detail: String = "") {
        print("\(ok ? "ok  " : "FAIL") \(name) \(ok ? "" : detail)")
        if !ok { failures += 1 }
    }
    private static func spin(_ t: Double) { RunLoop.current.run(until: Date().addingTimeInterval(t)) }

    /// An answer of `canClose`, which AppKit gives to a selector.
    private final class Closer: NSObject {
        var said: Bool?
        @objc func document(_ d: NSDocument, shouldClose: Bool, context: UnsafeMutableRawPointer?) { said = shouldClose }
    }

    static func run() {
        NSApplication.shared.setActivationPolicy(.prohibited)
        let args = CommandLine.arguments, pictures = args.firstIndex(of: "--png").flatMap { $0 + 1 < args.count ? URL(fileURLWithPath: args[$0 + 1]) : nil }
        let dir = FileManager.default.temporaryDirectory.appendingPathComponent("colophon-smoke-outside-\(getpid())")
        try! FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)
        defer { try? FileManager.default.removeItem(at: dir) }
        let before = Settings.store.volatileDomain(forName: UserDefaults.argumentDomain)
        func set(_ more: [String: Any]) { Settings.store.setVolatileDomain(before.merging(more) { $1 }, forName: UserDefaults.argumentDomain) }
        for engine in [2, 1] {
            print("TextKit \(engine)")
            // the watcher is off: each change is read when the check says so (`reloadFile`), not a moment later
            set(["textKit": engine, "reloadOnDiskChange": 0, "lineNumbers": 1, "statusBar": 1, "wrapLines": 1])
            all(dir, engine, pictures)
            walks(dir, engine)
        }
        set(["textKit": 2, "reloadOnDiskChange": 0])
        long(dir)
        set(["reloadOnDiskChange": 1])
        followed(dir)
        Settings.store.setVolatileDomain(before, forName: UserDefaults.argumentDomain)
        print(failures == 0 ? "OUTSIDE OK" : "OUTSIDE FAILED (\(failures))")
        exit(failures == 0 ? 0 : 1)
    }

    private struct Window {
        let doc: EditorDocument, c: EditorWindowController, url: URL
        var tv: EditorTextView { c.parts.textView }
        var out: OutsideChanges { c.outside }
        var text: String { c.currentString() }

        /// The other program's save, and the window reads it.
        func disk(_ text: String) { try! Data(text.utf8).write(to: url); c.reloadFile(nil); spin(0.1) }
        func type(_ s: String, at: Int, over n: Int = 0) { tv.insertText(s, replacementRange: NSRange(location: at, length: n)); spin(0.05) }
        func at(_ s: String) -> Int { (text as NSString).range(of: s).location }
        /// The top and bottom of a line on the screen, in the text view.
        func row(_ s: String) -> NSRect {
            let r = tv.firstRect(forCharacterRange: (text as NSString).range(of: s), actualRange: nil)
            return tv.convert(tv.window!.convertFromScreen(r), from: nil)
        }
        /// The line numbers that do not stand on the baseline of their line.
        var strayNumbers: [String] {
            let letters = tv.look?.baseline ?? (tv.font ?? editorFont()).ascender, length = (text as NSString).length      // a line is higher than its font
            return c.ruler.visibleRows().compactMap { r in
                guard r.location < length else { return nil }
                let line = tv.convert(tv.window!.convertFromScreen(tv.firstRect(forCharacterRange: NSRange(location: r.location, length: 0), actualRange: nil)), from: nil)
                return abs(line.minY + letters - r.baseline) < 2 ? nil : "\(r.line): \(r.baseline) in \(line.minY)"
            }
        }
        /// What a click at this place of the text view goes to, asked of the window as AppKit does.
        func hit(_ x: CGFloat, _ y: CGFloat) -> NSView? {
            guard let frame = tv.window?.contentView?.superview else { return nil }
            return frame.hitTest(tv.convert(NSPoint(x: x, y: y), to: nil))
        }
        func close() { doc.updateChangeCount(.changeCleared); doc.close() }
    }
    private static func open(_ dir: URL, _ name: String, _ text: String) -> Window {
        let url = dir.appendingPathComponent(name)
        try! Data(text.utf8).write(to: url)
        guard let doc = Smoke.open(url), let c = doc.controller else { print("FAIL open \(name)"); exit(1) }
        c.window?.setContentSize(NSSize(width: 720, height: 560)); spin(0.2)
        return Window(doc: doc, c: c, url: url)
    }
    private static func picture(_ w: Window, _ name: String, _ to: URL?) {
        guard let to, let view = w.c.window?.contentView, let rep = view.bitmapImageRepForCachingDisplay(in: view.bounds) else { return }
        spin(0.3)
        view.cacheDisplay(in: view.bounds, to: rep)
        try? rep.representation(using: .png, properties: [:])?.write(to: to.appendingPathComponent(name + ".png"))
    }

    private static func all(_ dir: URL, _ engine: Int, _ pictures: URL?) {
        let lines = (1...60).map { $0 % 4 == 0 ? "" : $0 % 7 == 0 ? "Line \($0) is a longer one that goes on and on until it has to wrap, because the window is not as wide as all that is said in it." : "Line \($0) of the text." }
        let start = lines.joined(separator: "\n") + "\n"
        func with(_ changes: [Int: String?], _ base: [String]? = nil) -> String {       // line number: other text, nil = taken out
            (base ?? lines).enumerated().compactMap { i, l in if let c = changes[i + 1] { return c }; return l }.joined(separator: "\n") + "\n"
        }

        // ---- taken and marked
        var w = open(dir, "a\(engine).md", start)
        w.tv.setSelectedRange(NSRange(location: w.at("Line 41"), length: 7))
        w.tv.scrollRangeToVisible(w.tv.selectedRange()); spin(0.2)
        let clip = w.c.parts.scroll.contentView, before = w.row("Line 41").minY - clip.bounds.minY
        w.disk(with([5: "Line 5, written anew.", 10: "Line 10 of the text.\nA new line.\nAnother one.", 13: nil]))
        check("the file's changes are in the text", w.text == with([5: "Line 5, written anew.", 10: "Line 10 of the text.\nA new line.\nAnother one.", 13: nil]))
        check("three places are marked, the window is unedited", w.out.places.map(\.old) == [["Line 5 of the text."], [], ["Line 13 of the text."]] && !w.doc.isDocumentEdited, "\(w.out.places) \(w.doc.isDocumentEdited)")
        check("the selection stays on its words", (w.text as NSString).substring(with: w.tv.selectedRange()) == "Line 41", (w.text as NSString).substring(with: w.tv.selectedRange()))
        check("... and they stay where they were on the screen", abs(w.row("Line 41").minY - clip.bounds.minY - before) < 1, "\(w.row("Line 41").minY - clip.bounds.minY) was \(before)")
        check("the status bar counts them", w.c.statusBar.outsideChanges == 3)
        w.tv.undoManager?.undo(); spin(0.1)
        check("one undo takes all of it back, marks too, which is an edit", w.text == start && w.out.places.isEmpty && w.doc.isDocumentEdited, "\(w.text == start) \(w.out.places)")
        w.tv.undoManager?.redo(); spin(0.1)
        check("redo brings both again, and the text is the file's", w.text.contains("written anew") && w.out.places.count == 3 && !w.doc.isDocumentEdited, "\(w.out.places)")
        check("still coloured by TextKit \(engine)", (w.tv.textLayoutManager != nil) == (engine == 2))

        // ---- signs and cards
        w.c.goTo(line: 1); spin(0.2)
        let first = w.out.places[0], new = w.out.places[1], gone = w.out.places[2]
        func near(_ a: CGFloat, _ b: CGFloat, _ by: CGFloat = 3) -> Bool { abs(a - b) <= by }
        if let s = w.out.sign(first.id)?.frame { check("a sign stands over its line", near(s.minY, w.row("Line 5, written").minY) && near(s.maxY, w.row("Line 5, written").maxY), "\(s) \(w.row("Line 5, written"))") } else { check("a sign stands over its line", false, "none") }
        if let s = w.out.sign(gone.id)?.frame { check("a wedge stands where a line was taken out", near(s.midY, w.row("Line 14").minY), "\(s) \(w.row("Line 14"))") } else { check("a wedge stands where a line was taken out", false, "none") }
        let next = w.row("Line 6 of").minY, row = w.row("Line 5, written").midY
        check("a click on the bar goes to the sign, one beside it into the text", w.hit(4, row) is ChangeSign && w.hit(60, row) === w.tv && w.hit(400, row) === w.tv, "\(String(describing: w.hit(4, row))) \(String(describing: w.hit(60, row)))")
        check("a click on a wedge goes to it, the line beside it takes none", w.hit(4, w.row("Line 14").minY) is ChangeSign && !(w.hit(200, w.row("Line 14").minY) is ChangeSign))
        w.out.sign(first.id)?.pressed?(); spin(0.1)
        if let card = w.out.card(first.id) {
            check("a click opens the old line under the new one", card.frame.minY >= w.row("Line 5, written").maxY - 1 && card.frame.maxY <= w.row("Line 6 of").minY + 1 && w.row("Line 6 of").minY > next + 20,
                  "\(card.frame) \(w.row("Line 5, written")) \(w.row("Line 6 of"))")
            check("it says what stood there", card.says.lines == "Line 5 of the text." && card.says.buttons == ["Put Back", "Keep"], "\(card.says)")
        } else { check("a click opens the old line under the new one", false, "no card") }
        w.out.toggle(new.id); w.out.toggle(gone.id); spin(0.1)
        check("new lines offer Take Out, lines that are gone Put Back", w.out.card(new.id)?.says.buttons == ["Take Out", "Keep"] && w.out.card(gone.id)?.says.lines == "Line 13 of the text.")
        check("every line number stands beside its line", w.strayNumbers.isEmpty, "\(w.strayNumbers)")
        picture(w, "taken-\(engine)", pictures)
        NSApp.appearance = NSAppearance(named: .darkAqua); w.c.window?.setContentSize(NSSize(width: 430, height: 560)); spin(0.3)
        check("in a narrow window the card is narrower and higher, the text comes after it", w.out.card(first.id).map { $0.frame.maxX <= w.tv.visibleRect.maxX && $0.frame.maxY <= w.row("Line 6 of").minY + 1 } == true && w.strayNumbers.isEmpty,
              "\(String(describing: w.out.card(first.id)?.frame)) \(w.tv.visibleRect) \(w.row("Line 6 of")) \(w.strayNumbers)")
        picture(w, "narrow-\(engine)", pictures)
        NSApp.appearance = NSAppearance(named: .aqua); w.c.window?.setContentSize(NSSize(width: 720, height: 560)); spin(0.3)
        check("the text knows nothing of the cards", w.text == with([5: "Line 5, written anew.", 10: "Line 10 of the text.\nA new line.\nAnother one.", 13: nil]) && !w.doc.isDocumentEdited)

        // ---- what a click does
        if let card = w.out.card(first.id) {
            let button = card.subviews.compactMap { $0 as? NSButton }.last!, at = w.tv.convert(NSPoint(x: button.bounds.midX, y: button.bounds.midY), from: button)
            check("a click on a card's button goes to the button, one beside it to the card", (w.hit(at.x, at.y) === button || w.hit(at.x, at.y)?.isDescendant(of: button) == true) && w.hit(card.frame.midX, card.frame.minY + 6)?.isDescendant(of: card) == true,
                  String(describing: w.hit(at.x, at.y)))
        }
        w.out.card(first.id)?.press("Put Back"); spin(0.1)
        check("Put Back is an edit", w.text.contains("Line 5 of the text.") && w.out.places.count == 2 && w.doc.isDocumentEdited, "\(w.out.places.count) \(w.doc.isDocumentEdited)")
        w.tv.undoManager?.undo(); spin(0.1)
        check("... that undo takes back, with its mark", w.text.contains("written anew") && w.out.places.count == 3 && w.out.places[0].open)
        w.out.card(gone.id)?.press("Put Back"); spin(0.1)
        check("lines that were taken out come back in their place", w.text.contains("\n\nLine 13 of the text.\nLine 14"), String(w.text.suffix(1200).prefix(200)))
        w.out.card(new.id)?.press("Take Out"); spin(0.1)
        check("new lines go", !w.text.contains("A new line."))
        w.out.card(first.id)?.press("Keep"); spin(0.1)
        check("Keep leaves the text and drops the mark, and the lines close up", w.text.contains("written anew") && w.out.places.isEmpty && near(w.row("Line 6 of").minY, next), "\(w.row("Line 6 of").minY) \(next)")
        w.close()

        // ---- typing
        w = open(dir, "b\(engine).md", start)
        w.disk(with([5: "Line 5, written anew.", 9: "Line 9, written anew."]))
        w.type("Mine. ", at: 0)
        check("a mark moves with the text above it", (w.text as NSString).substring(with: w.out.places[0].range) == "Line 5, written anew.\n", (w.text as NSString).substring(with: w.out.places[0].range))
        w.type("very ", at: w.at("written anew"))
        check("a mark goes when its line is edited", w.out.places.map(\.old) == [["Line 9 of the text."]], "\(w.out.places)")
        w.disk(with([5: "Line 5, written anew.", 9: "Line 9, a third time."]))
        check("a second save is one change in each place", w.out.places.map(\.old) == [["Line 9 of the text."]] && w.text.contains("a third time") && w.text.hasPrefix("Mine. ") && w.text.contains("very written"), "\(w.out.places)")
        w.disk(with([5: "Line 5, written anew."]))
        check("a change that is taken back leaves no mark", w.out.places.isEmpty, "\(w.out.places)")
        w.close()

        // ---- both changed the same lines
        w = open(dir, "c\(engine).md", start)
        w.type("my ", at: w.at("Line 6 of") + 10)
        w.type("my ", at: w.at("Line 11 of") + 11)
        let mine = w.text
        w.disk(with([6: "Line 6 of the other program.\nIt wrote two of them.", 11: nil]))
        check("where both changed a line the window's stays", w.text == mine && w.out.both == 2 && w.doc.isDocumentEdited, "\(w.out.places)")
        check("the strip says so and leads there", !w.c.strip.isHidden && w.c.strip.text.contains("2 places") && w.c.strip.titles == ["Show"], w.c.strip.text)
        if let card = w.out.card(w.out.places[0].id) {
            check("the other lines stand under it at once", card.says.lines == "Line 6 of the other program.\nIt wrote two of them." && card.says.buttons == ["Use This", "Keep Mine"] && !card.isHidden
                  && card.frame.minY >= w.row("Line 6 of my").maxY - 1 && card.frame.maxY <= w.row("Line 7 is").minY + 1, "\(card.frame) \(w.row("Line 6 of my")) \(w.row("Line 7 is"))")
        } else { check("the other lines stand under it at once", false, "no card") }
        picture(w, "both-\(engine)", pictures)
        w.type("own ", at: w.at("my the"))
        check("typing in such a line keeps the place", w.out.both == 2 && w.text.contains("Line 6 of own my"))
        var refused: Error?, saved = false
        w.doc.autosave(withImplicitCancellability: true) { refused = $0; saved = true }
        while !saved { spin(0.05) }
        check("the document is not saved by itself meanwhile", (refused as NSError?)?.code == NSUserCancelledError && (try? String(contentsOf: w.url, encoding: .utf8))?.contains("the other program") == true)
        let closer = Closer(), answer = #selector(Closer.document(_:shouldClose:context:))
        EditorDocument.answer = "cancel"
        w.doc.canClose(withDelegate: closer, shouldClose: answer, contextInfo: nil); spin(0.1)
        check("closing asks, and Cancel keeps the window", closer.said == false && w.out.both == 2, "\(String(describing: closer.said))")
        EditorDocument.answer = nil
        w.out.card(w.out.places[0].id)?.press("Use This"); spin(0.1)
        check("Use This puts the other lines in", w.text.contains("Line 6 of the other program.\nIt wrote two of them.\nLine 7") && !w.text.contains("own my") && w.out.both == 1)
        w.tv.undoManager?.undo(); spin(0.1)
        check("... and undo brings the place back", w.text.contains("own my") && w.out.both == 2)
        w.out.keep(w.out.places[0].id)
        w.out.card(w.out.places[0].id)?.press("Keep Mine"); spin(0.1)
        check("Keep Mine leaves the text; with the last one the strip goes", w.text.contains("own my") && w.out.places.isEmpty && w.c.strip.isHidden)
        var done = false, error: Error?
        w.doc.save(to: w.url, ofType: "Markdown and text", for: .saveOperation) { error = $0; done = true }
        while !done { spin(0.05) }
        check("... and Save writes it", error == nil && (try? String(contentsOf: w.url, encoding: .utf8)) == w.text)
        w.close()

        // ---- the save itself finds that both changed a line: it stops there, and the next one writes the window's
        w = open(dir, "clash\(engine).md", "one\ntwo\nthree\n")
        w.type("my ", at: 4)
        try! Data("one\ntwo, theirs\nthree\n".utf8).write(to: w.url)
        let onDisk = { (try? String(contentsOf: w.url, encoding: .utf8)) ?? "" }, once = Closer(), twice = Closer()
        w.doc.save(withDelegate: once, didSave: #selector(Closer.document(_:shouldClose:context:)), contextInfo: nil)
        for _ in 0..<60 where once.said == nil { spin(0.05) }
        check("a save that finds the other program's version of a line shows it and writes nothing", once.said == false && w.out.both == 1 && onDisk().contains("two, theirs") && w.doc.isDocumentEdited, "\(String(describing: once.said)) \(onDisk().debugDescription)")
        w.doc.save(withDelegate: twice, didSave: #selector(Closer.document(_:shouldClose:context:)), contextInfo: nil)
        for _ in 0..<60 where twice.said == nil { spin(0.05) }
        check("... and the next save writes the window's lines", twice.said == true && onDisk() == w.text && w.out.both == 1, onDisk().debugDescription)
        w.out.keepMine(); w.close()

        // ---- which place was seen counts, not how many there are
        w = open(dir, "seen\(engine).md", "one\ntwo\nthree\n")
        w.type("my ", at: 0); w.type("my ", at: w.at("three"))
        w.disk("one, theirs\ntwo\nthree\n")
        try! Data("my one\ntwo\nthree, theirs\n".utf8).write(to: w.url)
        let fifth = Closer()
        w.doc.save(withDelegate: fifth, didSave: #selector(Closer.document(_:shouldClose:context:)), contextInfo: nil)
        for _ in 0..<60 where fifth.said == nil { spin(0.05) }
        check("a save stops at a place nobody has seen, also when there are as many as before", fifth.said == false && w.out.places.map(\.theirs) == [["three, theirs"]] && onDisk().contains("three, theirs"), "\(w.out.places) \(onDisk().debugDescription)")
        // undo past a change of the file does not ask again about what was settled
        w.disk("my one\ntwo and more\nthree, theirs\n")
        w.out.card(w.out.places.last!.id)?.press("Keep Mine"); spin(0.1)
        w.tv.undoManager?.undo(); spin(0.1)
        check("undo does not ask again about lines that were settled with Keep Mine", w.out.both == 0 && w.text == "my one\ntwo\nmy three\n", "\(w.out.places) \(w.text.debugDescription)")
        w.close()

        // ---- quitting: the other program's lines go only when nothing holds the app back any more
        w = open(dir, "quit\(engine).md", "one\ntwo\n")
        let neighbour = open(dir, "quit2\(engine).md", "one\ntwo\n")
        for v in [w, neighbour] { v.type("my ", at: 0); v.disk("one, theirs\ntwo\n") }
        var leave: (() -> Void)?, answered = false, asked = 0
        EditorDocument.answers = { asked += 1; return asked == 1 ? "keep" : "cancel" }
        EditorDocument.reviewBeforeQuit { leave = $0; answered = true }
        check("Cancel at the second document keeps the first one's places too", answered && leave == nil && asked == 2 && w.out.both == 1 && neighbour.out.both == 1, "\(asked) \(w.out.both) \(neighbour.out.both)")
        EditorDocument.answers = { "keep" }
        EditorDocument.reviewBeforeQuit { leave = $0 }
        let still = w.out.both + neighbour.out.both
        leave?()
        check("... and they go when every answer is in", still == 2 && leave != nil && w.out.both + neighbour.out.both == 0, "\(still)")
        EditorDocument.answers = nil
        for v in [w, neighbour] { v.close() }

        // ---- the file is gone
        w = open(dir, "gone\(engine).md", "one\r\ntwo\r\n")
        try! FileManager.default.removeItem(at: w.url)
        w.c.reloadFile(nil); spin(0.1)
        check("a file that is gone is said in the strip", !w.c.strip.isHidden && w.c.strip.text.contains("not on the disk any more") && w.c.strip.titles == ["Write It Again"], w.c.strip.text)
        w.type("my ", at: 0)
        var tried: Error?, over = false
        w.doc.autosave(withImplicitCancellability: true) { tried = $0; over = true }
        for _ in 0..<60 where !over { spin(0.05) }
        check("... and is not written again by itself", over && (tried as NSError?)?.code == NSUserCancelledError && !FileManager.default.fileExists(atPath: w.url.path))
        try! Data("one\r\ntwo\r\n".utf8).write(to: w.url)
        w.c.reloadFile(nil); spin(0.1)
        check("... it is back: the strip goes, and the window is still edited", w.c.strip.isHidden && w.doc.isDocumentEdited && w.text == "my one\r\ntwo\r\n", w.c.strip.text)
        over = false
        w.doc.autosave(withImplicitCancellability: true) { tried = $0; over = true }
        for _ in 0..<60 where !over { spin(0.05) }
        check("... and is saved by itself again", over && tried == nil && onDisk() == "my one\r\ntwo\r\n", "\(String(describing: tried)) \(onDisk().debugDescription)")
        try! FileManager.default.removeItem(at: w.url)
        w.c.reloadFile(nil); spin(0.1)
        w.c.strip.press("Write It Again")
        for _ in 0..<60 where onDisk().isEmpty { spin(0.05) }
        check("Write It Again writes it with its line endings", onDisk() == "my one\r\ntwo\r\n" && w.c.strip.isHidden, "\(onDisk().debugDescription) \(w.c.strip.text)")
        let sixth = Closer()
        try! FileManager.default.removeItem(at: w.url)
        w.doc.save(withDelegate: sixth, didSave: #selector(Closer.document(_:shouldClose:context:)), contextInfo: nil)
        for _ in 0..<60 where sixth.said == nil { spin(0.05) }
        check("... and so does Save", sixth.said == true && onDisk() == "my one\r\ntwo\r\n" && !w.doc.isDocumentEdited, onDisk().debugDescription)
        try? FileManager.default.removeItem(at: w.url)
        for (word, goes, there) in [("cancel", false, false), ("drop", true, false), ("write", true, true)] {
            let last = Closer()
            EditorDocument.answer = word
            if word == "write" { w = open(dir, "gone-too\(engine).md", "one\n"); try! FileManager.default.removeItem(at: w.url) }
            w.doc.canClose(withDelegate: last, shouldClose: answer, contextInfo: nil)
            for _ in 0..<60 where last.said == nil { spin(0.05) }
            check("closing the window of a file that is gone asks, also without changes: \(word)", last.said == goes && FileManager.default.fileExists(atPath: w.url.path) == there, "\(String(describing: last.said))")
            if word != "cancel" { EditorDocument.answer = nil; w.close() }
        }
        EditorDocument.answer = nil

        // ---- a choice is an edit too: the window's line was saved over the other one, the program writes its own again, and the window's is chosen
        w = open(dir, "again\(engine).md", "one\ntwo\nthree\n")
        w.type("my ", at: 4)
        w.disk("one\ntwo, theirs\nthree\n")
        let third = Closer(), fourth = Closer()
        w.doc.save(withDelegate: third, didSave: #selector(Closer.document(_:shouldClose:context:)), contextInfo: nil)
        for _ in 0..<60 where third.said == nil { spin(0.05) }
        check("Save writes the window's line while its place waits", third.said == true && onDisk() == "one\nmy two\nthree\n" && w.out.both == 1 && !w.doc.isDocumentEdited, onDisk().debugDescription)
        w.disk("one\ntwo, theirs\nthree\n")
        check("the program's line again: the window is edited", w.text == "one\nmy two\nthree\n" && w.out.both == 1 && w.doc.isDocumentEdited, "\(w.out.places) \(w.doc.isDocumentEdited)")
        w.doc.updateChangeCount(.changeCleared)
        w.out.card(w.out.places[0].id)?.press("Keep Mine"); spin(0.1)
        check("... and after Keep Mine too", w.out.both == 0 && w.doc.isDocumentEdited)
        w.doc.canClose(withDelegate: fourth, shouldClose: answer, contextInfo: nil)
        for _ in 0..<60 where fourth.said == nil { spin(0.05) }
        check("... so closing writes the chosen line", fourth.said == true && onDisk() == "one\nmy two\nthree\n", onDisk().debugDescription)
        w.close()

        // ---- undo takes back what is in the text, not what waits for a choice: the file has the other lines still
        let six = "one\ntwo\nthree\nfour\nfive\nsix\n"
        func lineOf(_ i: Int) -> String { i < w.out.places.count ? (w.text as NSString).substring(with: w.out.places[i].range) : "no place" }
        w = open(dir, "waits\(engine).md", six)
        w.disk(six.replacingOccurrences(of: "six", with: "SIX"))
        w.type("my ", at: 0)
        w.disk(six.replacingOccurrences(of: "six", with: "SIX").replacingOccurrences(of: "one", with: "one, theirs"))
        w.tv.undoManager?.undo(); spin(0.1)
        check("undo of the typing leaves the place that waits", w.text.hasPrefix("one\n") && w.out.both == 1, "\(w.out.places) \(w.text.debugDescription)")
        w.tv.undoManager?.undo(); spin(0.1)
        check("... undo of a change of the file from before it too", w.text == six && w.out.both == 1 && lineOf(0) == "one\n", "\(w.out.places) \(w.text.debugDescription)")
        w.tv.undoManager?.redo(); spin(0.1)
        check("... and redo", w.out.places.map(\.kind) == [.both, .taken] && lineOf(0) == "one\n" && lineOf(1) == "SIX\n", "\(w.out.places)")
        w.close()
        w = open(dir, "between\(engine).md", six)
        w.type("my ", at: w.at("three"))
        w.disk("ONE\ntwo\nthree, theirs\nfour\nFIVE and more\nsix\n")
        check("a change with lines of both kinds", w.out.places.map(\.kind) == [.taken, .both, .taken] && w.text == "ONE\ntwo\nmy three\nfour\nFIVE and more\nsix\n", "\(w.out.places)")
        w.tv.undoManager?.undo(); spin(0.1)
        check("... undone: the place that waits stands at its line", w.text == "one\ntwo\nmy three\nfour\nfive\nsix\n" && w.out.places.map(\.kind) == [.both] && lineOf(0) == "my three\n", "\(w.out.places) \(lineOf(0).debugDescription)")
        w.tv.undoManager?.redo(); spin(0.1)
        check("... done again: all three do", w.out.places.map(\.kind) == [.taken, .both, .taken] && lineOf(1) == "my three\n", "\(w.out.places)")
        w.out.card(w.out.places[1].id)?.press("Use This"); spin(0.1)
        w.tv.undoManager?.undo(); spin(0.1)
        check("undo of Use This brings the choice back", w.out.both == 1 && lineOf(1) == "my three\n")
        w.tv.undoManager?.redo(); spin(0.1)
        check("... redo makes it again", w.out.both == 0 && w.text.contains("three, theirs"), "\(w.out.places) \(w.text.debugDescription)")
        w.close()

        // ---- undo past a change of the file, a file with a byte order mark
        w = open(dir, "past\(engine).md", "one\ntwo\nthree\n")
        w.type("my ", at: 0)
        w.disk("one\ntwo\nTHREE\n")
        w.tv.undoManager?.undo(); w.tv.undoManager?.undo(); spin(0.1)
        check("undo past a change of the file leaves an edited window", w.text == "one\ntwo\nthree\n" && w.doc.isDocumentEdited, w.text.debugDescription)
        w.close()
        w = open(dir, "bom\(engine).md", "\u{feff}one\ntwo\n")
        w.disk("\u{feff}one\nTWO\n")
        check("a byte order mark is no change", w.out.places.map(\.old) == [["two"]] && !w.doc.isDocumentEdited, "\(w.out.places) \(w.text.debugDescription)")
        w.close()

        // ---- both ends of the text
        for (name, text, other, mineAt) in [("the first line", "one\ntwo\n", "two\n", 0), ("the last line", "one\ntwo", "one\nthree", 4), ("the last line with a line break", "one\ntwo\n", "one\nthree\n", 4), ("an empty text", "", "new\n", 0)] {
            let e = open(dir, "end\(engine)-\(name.count).md", text)
            if !text.isEmpty { e.type("my ", at: mineAt) }
            e.disk(other)
            let had = e.text, places = e.out.places
            if text.isEmpty { check("\(name): the program's text is there", had == other && places.count == 1, "\(places) \(had.debugDescription)"); e.close(); continue }
            let card = places.first.flatMap { e.out.card($0.id) }
            check("\(name): both versions", places.count == 1 && had == (text as NSString).replacingCharacters(in: NSRange(location: mineAt, length: 0), with: "my ") && card.map { !$0.isHidden && $0.frame.height > 20 } == true, "\(places) \(String(describing: card?.frame))")
            card?.press("Use This"); spin(0.1)
            check("\(name): Use This makes it the file's", e.text == other, e.text.debugDescription)
            e.close()
        }
        w = open(dir, "tail\(engine).md", "one\ntwo\nthree")
        w.disk("one\ntwo")
        w.type(" and more", at: 7)
        w.out.places.first.map { w.out.putOther($0.id) }; spin(0.1)
        check("a last line that was taken out comes back after what was typed meanwhile", w.text == "one\ntwo and more\nthree" && w.out.places.isEmpty, "\(w.text.debugDescription) \(w.out.places)")
        w.close()
        w = open(dir, "top\(engine).md", start)
        w.disk(with([1: nil]))
        let top = w.row("Line 2 of").minY
        w.out.places.first.map { w.out.toggle($0.id) }; spin(0.1)
        if let card = w.out.places.first.flatMap({ w.out.card($0.id) }) { check("a first line that was taken out opens above the text", !card.isHidden && card.frame.maxY <= w.row("Line 2 of").minY + 1 && w.row("Line 2 of").minY > top + 20 && w.strayNumbers.isEmpty, "\(card.frame) \(w.row("Line 2 of"))") }
        else { check("a first line that was taken out opens above the text", false, "no card") }
        w.out.places.first.map { w.out.putOther($0.id) }; spin(0.1)
        check("... and comes back there", w.text == start)
        w.close()

        // ---- a Windows file, several at once, a rewritten file, no marks
        w = open(dir, "windows\(engine).md", "one\r\ntwo\r\nthree\r\nfour\r\nfive\r\n")
        w.disk("one\r\nTWO\r\nthree\r\nfour\r\nfive\r\nsix\r\n")
        check("a Windows file stays one", w.text == "one\r\nTWO\r\nthree\r\nfour\r\nfive\r\nsix\r\n" && w.out.taken == 2)
        w.out.putAllBack(); spin(0.1)
        check("Put All Back is one step", w.text == "one\r\ntwo\r\nthree\r\nfour\r\nfive\r\n" && w.out.places.isEmpty, w.text.debugDescription)
        w.tv.undoManager?.undo(); spin(0.1)
        check("... for undo too", w.text.contains("TWO") && w.out.taken == 2)
        w.out.keepAll()
        check("Keep All drops the marks", w.out.places.isEmpty && w.text.contains("TWO"))
        w.close()
        w = open(dir, "whole\(engine).md", start)
        let other = (1...50).map { "Another text, \($0)." }.joined(separator: "\n") + "\n"
        w.disk(other)
        check("a file that was written anew has no marks, the strip says so", w.text == other && w.out.places.isEmpty && w.c.strip.titles == ["Compare", "Put Back"], w.c.strip.text)
        picture(w, "whole-\(engine)", pictures)
        w.c.strip.press("Compare"); spin(0.2)
        picture(w, "compare-\(engine)", pictures)
        check("Compare marks what is new", !w.out.places.isEmpty && w.text == other && w.c.strip.isHidden)
        w.disk(start + "x\n"); w.c.strip.press("Put Back"); spin(0.1)
        check("Put Back brings the text before it", w.text == other, String(w.text.prefix(60)))
        w.close()
        w = open(dir, "twice\(engine).md", start)
        w.disk(other); w.disk(other + "y\n")
        check("a small change after it leaves the offer", w.c.strip.titles == ["Compare", "Put Back"] && w.out.taken == 1, "\(w.c.strip.titles) \(w.out.places)")
        w.c.strip.press("Put Back"); spin(0.1)
        check("... of the text before both", w.text == start && w.out.places.isEmpty && w.doc.isDocumentEdited, String(w.text.prefix(60)))
        w.close()
        w = open(dir, "typed\(engine).md", start)
        w.disk(other); w.type("Mine. ", at: 0)
        check("the first letter that is typed ends the offer", w.c.strip.isHidden && w.text == "Mine. " + other, w.c.strip.text)
        w.close()
    }

    /// Random texts, changes of the file and typing, then a walk through undo and redo: a place that waits for a choice waits at every step, and an undone change leaves it at its own lines.
    private static func walks(_ dir: URL, _ engine: Int) {
        var seed: UInt64 = 7
        func turn() { RunLoop.current.run(mode: .default, before: Date()) }       // each step is an event of its own, as for a person: its undo group closes
        func rnd(_ n: Int) -> Int { seed = seed &* 6364136223846793005 &+ 1442695040888963407; return Int((seed >> 33) % UInt64(n)) }
        func line() -> String { ["a", "b", "c", "", "dd", "ee \(rnd(5))", "x\(rnd(1000))"][rnd(7)] }
        func some(_ n: Int) -> [String] { (0..<rnd(n)).map { _ in line() } }
        func vary(_ t: String) -> String {
            var l = t.components(separatedBy: "\n")
            for _ in 0..<rnd(4) { let at = rnd(l.count + 1); l.replaceSubrange(at..<min(l.count, at + rnd(3)), with: some(3)) }
            return l.joined(separator: "\n")
        }
        let w = open(dir, "walk\(engine).md", "start\n")
        func file(_ t: String) { try! Data(t.utf8).write(to: w.url); w.doc.diskChanged(asked: true); turn() }
        func type(_ s: String, _ r: NSRange) { w.tv.insertText(s, replacementRange: r); w.tv.breakUndoCoalescing(); turn() }
        func lines(_ p: OutsideChanges.Place) -> [String] {
            var l = (w.text as NSString).substring(with: p.range).components(separatedBy: "\n")
            if p.gone { return [] }
            if !p.last { l.removeLast() }
            return l
        }
        var wrong: [String] = [], undone = 0, steps = 0
        for round in 0..<250 {
            var disk = (some(9) + [""]).joined(separator: "\n")
            try! Data(disk.utf8).write(to: w.url); w.doc.loadFromDisk(w.url)
            for _ in 0..<(1 + rnd(4)) {
                if rnd(2) == 0 { disk = vary(disk); file(disk) }
                else { let n = (w.text as NSString).length, from = rnd(n + 1); type(["", "q", "\n", "u\nv", "\n\n"][rnd(5)], NSRange(location: from, length: min(n - from, rnd(2) == 0 ? 0 : rnd(6)))) }
            }
            let before = w.text
            disk = vary(disk); file(disk)
            let after = w.text, now = w.out.places.filter { $0.kind == .both }, own = now.map(lines)
            if after != before {
                undone += 1
                w.tv.undoManager?.undo(); turn()
                if w.text != before { wrong.append("\(round): undo gives \(w.text.debugDescription), not \(before.debugDescription)") }
                for (p, l) in zip(now, own) where l != [""] {
                    guard let q = w.out.places.first(where: { $0.id == p.id }) else { wrong.append("\(round): a place went"); continue }
                    if lines(q) != l { wrong.append("\(round): \(l) is \(lines(q)) in \(before.debugDescription), was in \(after.debugDescription)") }
                }
                w.tv.undoManager?.redo(); turn()
                if w.text != after || w.out.places.filter({ $0.kind == .both }).map(lines) != own { wrong.append("\(round): redo gives \(w.text.debugDescription) \(w.out.places)") }
            }
            for _ in 0..<rnd(9) {
                if rnd(3) == 0 { w.tv.undoManager?.redo() } else { w.tv.undoManager?.undo() }
                turn()
                steps += 1
                let size = (w.text as NSString).length
                if now.contains(where: { p in !w.out.places.contains { $0.id == p.id } }) { wrong.append("\(round): lost on the way"); break }
                if w.out.places.contains(where: { NSMaxRange($0.range) > size }) { wrong.append("\(round): a place outside the text"); break }
            }
        }
        check("250 random walks through undo and redo lose no place that waits (\(undone) changes undone, \(steps) steps)", wrong.isEmpty && undone > 50, "\(wrong.count): " + wrong.prefix(4).joined(separator: "; "))
        w.close()
    }

    /// A long document of which every other line changed: the work grows with what is on the screen, not with the file.
    private static func long(_ dir: URL) {
        let lines = (0..<20_000).map { "Line \($0) of a long document, with some words in it." }
        let w = open(dir, "long.md", lines.joined(separator: "\n") + "\n")
        let t = Date()
        w.disk(lines.enumerated().map { $0 % 2 == 0 ? $1 : $1 + " More." }.joined(separator: "\n") + "\n")
        let took = Date().timeIntervalSince(t), views = w.tv.subviews.filter { $0 is ChangeSign }.count
        print("     10,000 places in 20,000 lines: \(String(format: "%.2f", took)) s, \(views) signs")
        check("a long document has signs for the lines on the screen only", w.out.taken == 10_000 && views > 0 && views < 60, "\(w.out.taken) \(views)")
        let s = Date()
        for i in 0..<50 { w.c.parts.scroll.contentView.scroll(to: NSPoint(x: 0, y: 400 * i)) }
        w.type("x", at: 0)
        print("     fifty steps of scrolling and a letter: \(String(format: "%.2f", Date().timeIntervalSince(s))) s")
        w.close()
    }

    /// With the real watcher and real saves.
    private static func followed(_ dir: URL) {
        let start = (1...30).map { "Line \($0)." }.joined(separator: "\n") + "\n"
        let w = open(dir, "live.md", start)
        spin(0.3)
        try! Data(start.replacingOccurrences(of: "Line 3.", with: "Line three.").utf8).write(to: w.url, options: .atomic)
        for _ in 0..<40 where w.out.taken == 0 { spin(0.1) }
        check("the watcher finds a file that was replaced", w.out.taken == 1 && w.text.contains("Line three.") && !w.doc.isDocumentEdited)
        w.type("Mine. ", at: w.at("Line 20.")); spin(0.1)
        // a save right after the other program's, before the watcher has told of it
        try! Data(start.replacingOccurrences(of: "Line 3.", with: "Line three.").replacingOccurrences(of: "Line 9.", with: "Line nine.").utf8).write(to: w.url, options: .atomic)
        let closer = Closer()
        w.doc.save(withDelegate: closer, didSave: #selector(Closer.document(_:shouldClose:context:)), contextInfo: nil)
        for _ in 0..<60 where closer.said == nil { spin(0.1) }
        let file = (try? String(contentsOf: w.url, encoding: .utf8)) ?? ""
        check("a save at the same moment keeps both changes, and asks nothing", closer.said == true && file == w.text && file.contains("Line nine.") && file.contains("Mine. Line 20.") && file.contains("Line three."), "\(String(describing: closer.said)) \(file.prefix(200))")
        check("... and the window is saved", !w.doc.isDocumentEdited && w.out.taken == 2, "\(w.out.places)")
        try! Data([0xff, 0xfe, 0x00, 0xd8, 0x0a]).write(to: w.url, options: .atomic)
        for _ in 0..<40 where !w.doc.notUTF8 { spin(0.1) }
        check("a file that is no text any more is shown read-only, as before", w.doc.notUTF8 && !w.tv.isEditable && w.out.places.isEmpty)
        w.close()
    }
}
