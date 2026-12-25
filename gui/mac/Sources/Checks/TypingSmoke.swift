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
        let dir = FileManager.default.temporaryDirectory.appendingPathComponent("colophon-smoke-typing-\(getpid())")
        try! FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)
        for e in [2, 1] {
            engine = e
            print("TextKit \(e)")
            lines(dir, pictures)
            lineEnds(dir)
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
        let doc = try! EditorDocument(contentsOf: url, ofType: "Markdown and text")
        doc.makeWindowControllers()
        doc.controller!.window!.layoutIfNeeded()
        turn()
        return Window(doc: doc, c: doc.controller!)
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
            tv.undoManager?.undo(); turn()
            check("\(name): one undo takes the paste back", w.text == "one\(end)\(end)two\(end)" || w.text == "one\(end)two\(end)", w.text.debugDescription)
            w.close()
        }
        let n = open(dir, "none-\(engine).md", "one")
        n.tv.setSelectedRange(NSRange(location: 3, length: 0)); n.tv.insertNewline(nil); turn()
        check("a file of one line gets the Mac's", n.text == "one\n", n.text.debugDescription)
        n.close()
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
