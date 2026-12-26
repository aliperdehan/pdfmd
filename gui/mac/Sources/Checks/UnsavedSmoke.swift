import Cocoa
import WebKit

/// `pdfmdedit --smoke-unsaved`: a text that has no place yet, in a studio window that is never shown, against the real `pdfmd --serve-new`: it
/// opens at once, its first save takes it and its picture to the place chosen and the window goes on there, closing and quitting ask, and what
/// was not saved when the app ended opens again.
enum UnsavedSmoke {
    static func run() {
        NSApplication.shared.setActivationPolicy(.prohibited)
        var failures = 0
        func check(_ name: String, _ ok: Bool, _ detail: String = "") {
            print("\(ok ? "ok  " : "FAIL") \(name) \(ok ? "" : detail)")
            if !ok { failures += 1 }
        }
        let fm = FileManager.default, js = WebSmoke.js, long = Settings.number("studioServerTimeout") + 15
        let dir = fm.temporaryDirectory.appendingPathComponent("colophon-unsaved-\(getpid())").resolvingSymlinksInPath()
        let home = dir.appendingPathComponent("Thesis"), store = dir.appendingPathComponent("data")
        try! fm.createDirectory(at: home.appendingPathComponent("images"), withIntermediateDirectories: true)
        defer { try? fm.removeItem(at: dir) }
        setenv("XDG_DATA_HOME", store.path, 1)              // never the real one
        try! Data("theirs".utf8).write(to: home.appendingPathComponent("images/untitled-1.png"))
        let picture = dir.appendingPathComponent("pot.png")
        try! Data("mine".utf8).write(to: picture)
        func text(_ c: WebStudioController) -> String { js(c, "window.__app.editor.getText()") as? String ?? "" }
        func same(_ a: URL?, _ b: URL) -> Bool { a?.resolvingSymlinksInPath().path == b.resolvingSymlinksInPath().path }
        func read(_ file: URL) -> String { (try? String(contentsOf: file, encoding: .utf8)) ?? "nothing" }
        func opened(_ given: String) -> WebStudioController {
            var ok: Bool?
            let c = WebStudioController.openUnsaved(text: given) { ok = $0 }
            _ = PDFSmoke.wait(long) { ok != nil }
            check("a text without a place opens at once", ok == true && text(c) == given, c.failure ?? text(c))
            return c
        }

        let c = opened("# My first *thesis*: a/b {#x}\n\nHello.\n")
        guard let waits = c.folder else { print("FAIL no folder"); exit(1) }
        check("... from a folder in pdfmd's data folder, as untitled.md", waits.resolvingSymlinksInPath().path.hasPrefix(store.path) && waits.deletingLastPathComponent().lastPathComponent == "unsaved" && c.state["cur"] as? String == "untitled.md" && c.state["tabs"] as? Int == 1, "\(waits.path) \(c.state)")
        check("... which is remembered while the window is open", WebStudioController.remembered == [waits.path])
        check("... and shows as unsaved, though its text is kept", PDFSmoke.wait(8) { c.window?.isDocumentEdited == true && read(waits.appendingPathComponent("untitled.md")).contains("Hello.") }, "\(c.state)")
        check("the window is called Untitled", c.window?.title == "untitled.md — Untitled", c.window?.title ?? "")
        c.filesAnswer = [picture]
        _ = js(c, "window.__app.editor.setSelection(window.__app.editor.getText().length); window.appCommand('insert.image')")
        check("a picture can be put in", PDFSmoke.wait(10) { text(c).contains("](images/untitled-1.png)") }, text(c))

        var proposed = ""
        c.placeAnswer = { proposed = $0; return nil }
        c.saveDocument(nil)
        check("Save asks for a place and proposes the title", PDFSmoke.wait(8) { !proposed.isEmpty } && proposed == "My first thesis- a-b.md", proposed)
        WebSmoke.spin(0.3)
        check("... cancelled, all stays as it was", c.unsaved && !c.placing && c.folder == waits && js(c, "document.body.inert") as? Bool == false)
        c.placeAnswer = { _ in dir.appendingPathComponent("no such folder/x.md") }
        c.saveDocument(nil)
        check("a place that cannot be written is said, and the text can be edited on", PDFSmoke.wait(long) { c.failedPlace != nil } && c.failedPlace?.contains("no folder") == true && c.unsaved && js(c, "document.body.inert") as? Bool == false, c.failedPlace ?? "nil")
        c.placeAnswer = { _ in home.appendingPathComponent("thesis.md") }
        let server = c.server?.lastPid, window = c.window, page = c.web
        c.saveDocument(nil)
        check("saved, the same window goes on in the folder there", PDFSmoke.wait(long) { c.web !== page || c.failure != nil } && c.failure == nil && same(c.folder, home) && c.window === window && !c.unsaved, "\(c.failure ?? "") \(c.folder?.path ?? "")")
        check("... on the text, saved now", PDFSmoke.wait(8) { c.state["cur"] as? String == "thesis.md" && c.window?.isDocumentEdited == false }, "\(c.state)")
        check("... with its picture under a free name", read(home.appendingPathComponent("images/untitled-1.png")) == "theirs" && read(home.appendingPathComponent("images/untitled-1-2.png")) == "mine"
              && text(c).contains("](images/untitled-1-2.png)") && read(home.appendingPathComponent("thesis.md")) == text(c), text(c))
        check("... and the first folder and its server are gone", PDFSmoke.wait(10) { !fm.fileExists(atPath: waits.path) && server.map { kill($0, 0) != 0 } == true } && WebStudioController.remembered.isEmpty)
        _ = js(c, "window.__app.editor.replaceSelection('More. ', false); 0")
        c.saveDocument(nil)
        check("the next save asks nothing", PDFSmoke.wait(8) { read(home.appendingPathComponent("thesis.md")).contains("More. ") })
        c.window?.close()

        // closing and quitting
        let d = opened("Not wanted.\n"), second = d.folder!
        d.quitAnswer = .cancel
        check("closing asks, and Cancel keeps the window", !d.windowShouldClose(d.window!) && PDFSmoke.wait(8) { !d.settling } && !d.closed && fm.fileExists(atPath: second.path))
        d.quitAnswer = .discard
        _ = d.windowShouldClose(d.window!)
        check("... Don't Save closes it and takes the folder away", PDFSmoke.wait(long) { d.closed } && !fm.fileExists(atPath: second.path) && WebStudioController.remembered.isEmpty)
        let e = opened(""), third = e.folder!
        e.quitAnswer = .cancel
        _ = e.windowShouldClose(e.window!)
        check("an empty one closes without a question", PDFSmoke.wait(long) { e.closed } && !fm.fileExists(atPath: third.path), "closed: \(e.closed)\(e.settling ? ", still waits for the page" : ""); in its folder: \((try? fm.contentsOfDirectory(atPath: third.path)) ?? []); \(e.state)")
        let f = opened("Kept at the quit.\n"), fourth = f.folder!
        f.quitAnswer = .save
        f.placeAnswer = { _ in home.appendingPathComponent("quit.md") }
        var leaves: Bool?
        WebStudioController.reviewBeforeQuit { leaves = $0 }
        check("quitting with Save asks for the place, then lets the app quit", PDFSmoke.wait(long) { leaves != nil } && leaves == true && read(home.appendingPathComponent("quit.md")) == "Kept at the quit.\n" && !fm.fileExists(atPath: fourth.path))

        // the app ended without asking
        let left = fourth.deletingLastPathComponent().appendingPathComponent("20260101-000000-abcdef"), empty = left.deletingLastPathComponent().appendingPathComponent("20260101-000000-fedcba")
        for (folder, words) in [(left, "Typed before the crash.\n"), (empty, "")] {
            try! fm.createDirectory(at: folder, withIntermediateDirectories: true)
            try! words.write(to: folder.appendingPathComponent("untitled.md"), atomically: true, encoding: .utf8)
            WebStudioController.remember(folder)
        }
        WebStudioController.reopenUnsaved()
        let back = WebStudioController.all
        check("the next start opens what was not saved, not an empty text", back.count == 1 && PDFSmoke.wait(long) { back[0].ready || back[0].failure != nil } && PDFSmoke.wait(8) { text(back[0]) == "Typed before the crash.\n" } && WebStudioController.remembered == [left.path], "\(WebStudioController.remembered)")
        if let g = back.first {
            check("... still unsaved", g.unsaved && PDFSmoke.wait(5) { g.window?.isDocumentEdited == true })
            AppDelegate.plainWindow(from: g)
            let plain = { NSDocumentController.shared.documents.compactMap { $0 as? EditorDocument }.first }
            check("back in a plain window the text is unsaved there, and the studio is gone", PDFSmoke.wait(10) { g.closed } && plain()?.controller?.currentString() == "Typed before the crash.\n" && plain()?.isDocumentEdited == true && plain()?.fileURL == nil && !fm.fileExists(atPath: left.path),
                  "closed \(g.closed) text \(plain()?.controller?.currentString() ?? "nil") edited \(plain()?.isDocumentEdited ?? false) url \(plain()?.fileURL?.path ?? "nil") folder \(fm.fileExists(atPath: left.path))")
        }
        let old = WebStudioController.openUnsaved(serveCommand: "false")
        check("where pdfmd cannot do it the window says so, and closes without a question", PDFSmoke.wait(10) { old.failure != nil } && { old.settleUnsaved { _ in }; return old.closed }())
        print(failures == 0 ? "UNSAVED SMOKE: all ok" : "UNSAVED SMOKE: \(failures) failed")
        try? fm.removeItem(at: dir)
        exit(failures == 0 ? 0 : 1)
    }
}
