import Cocoa
import PDFKit
import WebKit

/// `pdfmdedit --smoke-live PDFMD`: the live view beside a text (never shown on the screen), against a real `pdfmd --serve` (PDFMD is the program, scripts/pdfmd of a checkout) and the real
/// pandoc: what is typed is in it before it is saved, the matching lines are marked on both sides, a double click and a link go where they should, it follows the scrolling, the PDF's
/// age is said, and without a server pandoc's own page takes its place.
enum LiveSmoke {
    static func run(_ program: String) {
        NSApplication.shared.setActivationPolicy(.prohibited)
        Settings.store.set(120, forKey: "studioPreviewDelayMs"); Settings.store.set(60, forKey: "studioScrollDelayMs")
        var failures = 0
        func check(_ name: String, _ ok: Bool, _ detail: String = "") {
            print("\(ok ? "ok  " : "FAIL") \(name) \(detail)")
            if !ok { failures += 1 }
        }
        func wait(_ t: Double, _ cond: () -> Bool) -> Bool { PDFSmoke.wait(t, cond) }
        let own = "python3 '\(URL(fileURLWithPath: program).standardizedFileURL.path)'"
        FolderServer.commandOverride = own
        StudioController.servesInChecks = true

        let fm = FileManager.default, dir = URL(fileURLWithPath: NSTemporaryDirectory()).appendingPathComponent("colophon smoke live \(getpid())")
        try! fm.createDirectory(at: dir.appendingPathComponent("parts"), withIntermediateDirectories: true)
        defer { try? fm.removeItem(at: dir) }
        var text = "---\ntitle: A title\n---\n\n# Start\n\nThe first paragraph\nhas two lines.\n\nMath $x^2$ and [a part](parts/10-one.md).\n\n| Bird | Count |\n|---|---|\n| heron | 3 |\n| egret | 1 |\n\n- first thing\n- second thing\n\n<script>document.body.dataset.ran = 1</script>\n\n"
        for i in 1...120 { text += "Paragraph \(i): the quick brown fox jumps over the lazy dog, again and again and again.\n\n" }
        text += "## The end\n\nlast words\n"
        let file = dir.appendingPathComponent("a text.md"), part = dir.appendingPathComponent("parts/10-one.md")
        try! text.write(to: file, atomically: true, encoding: .utf8); try! "# One\n\nof the parts\n".write(to: part, atomically: true, encoding: .utf8)

        guard let c = Smoke.open(file)?.controller else { print("FAIL open"); exit(1) }
        let s = c.studio, tv = c.parts.textView
        func js(_ code: String) -> Any? {
            var value: Any?, done = false
            s.pane?.live?.web.evaluateJavaScript(code) { r, _ in value = r; done = true }
            _ = wait(5) { done }
            return value
        }
        func line(of needle: String) -> Int { (tv.string as NSString).substring(to: (tv.string as NSString).range(of: needle).location).components(separatedBy: "\n").count }
        c.window!.setFrame(NSRect(x: 0, y: 0, width: 900, height: 600), display: false)
        s.show(growWindow: true)
        c.window!.layoutIfNeeded()
        check("the live view is drawn by pdfmd's server", wait(30) { s.pane?.live?.drawings ?? 0 >= 1 }, "\(s.pane?.status.stringValue ?? "no pane")")
        check("it has the text, the maths too", (js("document.querySelector('#live h1:last-of-type, #live h1').innerText") as? String)?.isEmpty == false && js("!!document.querySelector('#live math')") as? Bool == true)
        check("nothing but the view is on the page", js("['#topbar', '#rail', '#side', '#status', '#editorPane'].every(q => !document.querySelector(q).getClientRects().length) && document.querySelector('#liveView').getClientRects().length === 1") as? Bool == true)
        check("it fills the pane, pandoc's page is hidden", s.pane!.live!.frame.width == s.pane!.bounds.width && s.pane!.html.isHidden && js("document.querySelector('#liveView').clientWidth > innerWidth - 30") as? Bool == true)
        check("the page's own header is not there, and its ground is the text's", js("document.querySelector('#previewHead').getClientRects().length === 0 && document.querySelector('#previewBody').getBoundingClientRect().top === 0") as? Bool == true
            && { let rgb = (js("getComputedStyle(document.querySelector('#previewBody')).backgroundColor") as? String ?? "").components(separatedBy: CharacterSet(charactersIn: "0123456789").inverted).compactMap(Int.init)
                 let own = tv.backgroundColor.usingColorSpace(.sRGB)!; return rgb.count >= 3 && zip(rgb, [own.redComponent, own.greenComponent, own.blueComponent]).allSatisfy { abs(Double($0) - Double($1) * 255) <= 1.5 } }(),
              "\(js("getComputedStyle(document.querySelector('#previewBody')).backgroundColor") ?? "nil") \(tv.backgroundColor)")
        check("a script in the text does not run", js("document.body.dataset.ran === undefined") as? Bool == true)
        check("one server for the folder", FolderServer.running == 1)

        // typing
        let before = s.pane!.live!.drawings
        for word in ["NOT", "-", "SAVED "] { tv.insertText(word, replacementRange: NSRange(location: (tv.string as NSString).range(of: "The first paragraph").location, length: 0)); _ = wait(0.03) { false } }
        check("typing is in it after a pause, before it is saved", wait(15) { js("document.querySelector('#live').innerText.includes('SAVED ')") as? Bool == true } && !(try! String(contentsOf: file, encoding: .utf8)).contains("SAVED"))
        check("... in one drawing or two, not one per key", s.pane!.live!.drawings - before <= 2, "\(s.pane!.live!.drawings - before)")

        // matching lines, both ways
        let whole = tv.string as NSString
        tv.setSelectedRange(whole.range(of: "has two"))
        check("a selection marks its paragraph in the view", wait(5) { (js("[...document.querySelectorAll('#live .mirror')].map(n => n.innerText).join('|')") as? String ?? "").contains("has two lines") }, "\(js("[...document.querySelectorAll('#live .mirror')].map(n => n.innerText).join('|')") ?? "nil")")
        for (words, tag) in [("egret", "TR"), ("second thing", "LI")] {
            tv.setSelectedRange(whole.range(of: words))
            check("a selection in a \(tag == "TR" ? "table" : "list") marks that one \(tag == "TR" ? "row" : "item")", wait(5) { js("[...document.querySelectorAll('#live .mirror')].map(n => n.tagName + n.innerText.replace(/\\s+/g, ' ')).join('|')") as? String == (tag == "TR" ? "TRegret 1" : "LIsecond thing") },
                  "\(js("[...document.querySelectorAll('#live .mirror')].map(n => n.tagName + n.innerText).join('|')") ?? "nil")")
        }
        tv.setSelectedRange(NSRange(location: 0, length: 0))
        let over = "(t => { const n = [...document.querySelectorAll('#live p[data-pos], #live h2[data-pos], #live h1[data-pos]')].find(n => n.innerText.includes(t)); n.dispatchEvent(new MouseEvent('EVENT', {bubbles: true})); return n.dataset.pos })('WORDS')"
        _ = js(over.replacingOccurrences(of: "EVENT", with: "mouseover").replacingOccurrences(of: "WORDS", with: "has two lines"))
        let expected = whole.lineRange(for: whole.range(of: "has two"))
        let lines = NSRange(location: whole.lineRange(for: whole.range(of: "The first paragraph")).location, length: NSMaxRange(expected) - 1 - whole.lineRange(for: whole.range(of: "The first paragraph")).location)
        check("the pointer over a paragraph marks its lines in the text", wait(5) { s.marked == [lines] }, "\(s.marked) \(lines)")
        _ = js("document.documentElement.dispatchEvent(new MouseEvent('mouseout', {bubbles: true}))")
        check("the marks go when the pointer leaves the view", wait(5) { s.marked.isEmpty })
        _ = js(over.replacingOccurrences(of: "EVENT", with: "mouseover").replacingOccurrences(of: "WORDS", with: "has two lines"))
        _ = wait(5) { !s.marked.isEmpty }
        tv.insertText(" ", replacementRange: NSRange(location: whole.length, length: 0))
        check("typing takes the marks away", s.marked.isEmpty)
        let drawn = s.pane!.live!.drawings
        _ = wait(15) { s.pane!.live!.drawings > drawn }
        _ = js(over.replacingOccurrences(of: "EVENT", with: "mouseover").replacingOccurrences(of: "WORDS", with: "has two lines"))
        check("... and the same paragraph marks them again once it is drawn", wait(5) { s.marked == [lines] }, "\(s.marked)")
        _ = js(over.replacingOccurrences(of: "EVENT", with: "dblclick").replacingOccurrences(of: "WORDS", with: "The end"))
        check("a double click puts the caret at that block", wait(5) { tv.selectedRange().location == (tv.string as NSString).range(of: "## The end").location }, "\(tv.selectedRange())")

        // scrolling
        c.goTo(line: line(of: "Paragraph 60:"))
        let clip = c.parts.scroll.contentView
        clip.scroll(to: NSPoint(x: 0, y: clip.bounds.minY + 5)); c.parts.scroll.reflectScrolledClipView(clip)
        let topBlock = "(() => { const v = document.querySelector('#liveView'), t = v.getBoundingClientRect().top; const n = [...document.querySelectorAll('#live p[data-pos]')].find(n => n.getBoundingClientRect().bottom > t + 2); return +(/Paragraph (\\d+)/.exec(n.innerText) || [0, 0])[1] })()"
        func topParagraph() -> Int {        // of the text's window
            guard let at = c.parts.highlighter?.visibleCharacters()?.location else { return -1 }
            let rest = (tv.string as NSString).substring(from: at)
            return rest.range(of: #"Paragraph \d+"#, options: .regularExpression).flatMap { Int(rest[$0].dropFirst(10)) } ?? -1
        }
        check("the view follows the text's first line", wait(5) { abs((js(topBlock) as? Int ?? -99) - topParagraph()) <= 1 && topParagraph() > 30 }, "view \(js(topBlock) ?? "nil"), text \(topParagraph())")
        clip.scroll(to: .zero); c.parts.scroll.reflectScrolledClipView(clip)
        check("... and back to the top", wait(5) { js("document.querySelector('#liveView').scrollTop") as? Int == 0 })

        // the other way: the wheel over the view
        let wheel = "(y => { const v = document.querySelector('#liveView'); v.dispatchEvent(new WheelEvent('wheel', {bubbles: true})); v.scrollTop = y < 0 ? v.scrollHeight : y; v.dispatchEvent(new Event('scroll')); return v.scrollTop })(Y)"
        let half = (js("document.querySelector('#liveView').scrollHeight") as? Double ?? 0) / 2, caretWas = tv.selectedRange()
        let stood = js(wheel.replacingOccurrences(of: "Y", with: "\(Int(half))")) as? Double ?? -1
        check("the text follows the view", wait(5) { topParagraph() > 10 && abs((js(topBlock) as? Int ?? -99) - topParagraph()) <= 1 }, "view \(js(topBlock) ?? "nil"), text \(topParagraph())")
        _ = wait(1) { false }
        check("... which stays where it was put, and the caret too", abs((js("document.querySelector('#liveView').scrollTop") as? Double ?? -9) - stood) < 1 && tv.selectedRange() == caretWas && stood > 0, "\(stood)")
        _ = js(wheel.replacingOccurrences(of: "Y", with: "-1"))
        check("... to the end", wait(5) { clip.bounds.maxY >= tv.frame.maxY - 2 }, "\(clip.bounds) of \(tv.frame)")
        _ = js(wheel.replacingOccurrences(of: "Y", with: "0"))
        check("... and to the top", wait(5) { c.parts.highlighter?.visibleCharacters()?.location == 0 })
        c.toggleScrollTogether(nil)
        _ = js(wheel.replacingOccurrences(of: "Y", with: "\(Int(half))")); _ = wait(1) { false }
        check("Scroll Together off: the text stays", c.parts.highlighter?.visibleCharacters()?.location == 0 && !Settings.flag("studioFollow"))
        c.toggleScrollTogether(nil)
        check("... on again: the view is where the text is", wait(5) { js("document.querySelector('#liveView').scrollTop") as? Int == 0 })

        // a link, the window's colours, the PDF's age
        _ = js("document.querySelector('#live a[href=\"parts/10-one.md\"]').click()")
        check("a link opens the file in a tab of this window", wait(10) { NSDocumentController.shared.documents.contains { $0.fileURL?.lastPathComponent == "10-one.md" } })
        Settings.set("theme", "Lakritz"); Settings.set("themeDark", "Lakritz")
        check("a dark theme makes the view dark too", wait(5) { js("document.documentElement.dataset.look") as? String == "dark" })
        Settings.set("theme", nil); Settings.set("themeDark", nil)
        let pdf = dir.appendingPathComponent("a text.pdf")
        let made = PDFDocument(); for i in 0..<2 { made.insert(PDFPage(), at: i) }
        made.write(to: pdf)
        s.showBuilt(pdf)
        check("a PDF of a text that is not saved is called older", s.showsPDF && s.pane!.live!.isHidden && s.pane!.status.stringValue == "a text.pdf is older than the text", s.pane!.status.stringValue)
        c.document?.updateChangeCount(.changeCleared)
        try! fm.setAttributes([.modificationDate: Date().addingTimeInterval(-60)], ofItemAtPath: file.path)
        s.sayPDF()
        check("one made after the text is not", s.pane!.status.stringValue == "a text.pdf", s.pane!.status.stringValue)
        s.setMode(pdf: false)
        check("back to the live view", !s.pane!.live!.isHidden && s.pane!.pdf.isHidden)

        // a part, by its own name in the folder; then no server
        if let p = NSDocumentController.shared.documents.first(where: { $0.fileURL?.lastPathComponent == "10-one.md" }) as? EditorDocument, let pc = p.controller {
            pc.studio.show(growWindow: true)
            check("a part has its live view, by the same server", wait(20) { pc.studio.pane?.live?.drawings ?? 0 >= 1 } && FolderServer.running == 1, pc.studio.pane?.status.stringValue ?? "")
            pc.studio.hide()
        } else { check("the part is an editor's document", false) }
        s.hide()
        check("the pane shut: the server ends with it", wait(5) { FolderServer.running == 0 })
        FolderServer.commandOverride = "/usr/bin/false"
        s.show(growWindow: true)
        check("without a server pandoc's own page is there", wait(20) { s.pane!.live == nil && !s.pane!.html.isHidden && s.pane!.html.loads >= 1 }, s.pane!.status.stringValue)
        FolderServer.commandOverride = own
        s.reload()
        check("Reload tries the server again", wait(20) { s.pane!.live?.drawings ?? 0 >= 1 && s.pane!.html.isHidden }, s.pane!.status.stringValue)
        s.close(); FolderServer.stopAll()
        print(failures == 0 ? "LIVE SMOKE OK" : "LIVE SMOKE FAILED (\(failures))")
        exit(failures == 0 ? 0 : 1)
    }
}
