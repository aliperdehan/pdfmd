import Cocoa
import UniformTypeIdentifiers
import WebKit

/// A text that has no place yet, in the studio. pdfmd keeps it in a folder of its own (`--serve-new`), so the live view, Build and a pasted
/// picture work at once. The first save asks where it belongs: pdfmd copies the text and what was put in to that place, and the window goes on
/// in the folder there, with its tabs. Closing and quitting ask; a text that nobody wants goes with its folder. The folders of the open ones are
/// remembered, so that a crash loses nothing: the next start opens them again.
extension WebStudioController {
    /// On its way from the folder it waited in: its server, which has to give up that folder, and what each file is called at the new place.
    struct Move { let names: [String: String]; let server: StudioServer?; let folder: URL }

    private static let key = "studioUnsaved"
    static var remembered: [String] { Settings.store.stringArray(forKey: key) ?? [] }
    static func remember(_ folder: URL) { Settings.store.set(remembered.filter { $0 != folder.path } + [folder.path], forKey: key) }
    static func forget(_ folder: URL) { Settings.store.set(remembered.filter { $0 != folder.path }, forKey: key) }

    /// A new text, or with `folder` one that was not saved when Colophon ended. `done(true)`: the page has the text.
    @discardableResult
    static func openUnsaved(text: String = "", folder: URL? = nil, serveCommand: String? = nil, done: ((Bool) -> Void)? = nil) -> WebStudioController {
        let c = WebStudioController(folder: folder, serveCommand: serveCommand, unsaved: true)
        c.showWindow(nil)
        c.window?.makeKeyAndOrderFront(nil)
        if text.isEmpty { if let done { c.whenReady(done) } } else { c.adopt(text: text, done: done ?? { _ in }) }
        return c
    }

    /// At the start of the app: the texts that were not saved when it ended without asking. Not where another Colophon runs, which has them open.
    static func reopenUnsaved() {
        for path in remembered {
            let folder = URL(fileURLWithPath: path), first = folder.appendingPathComponent("untitled.md")
            let files = (try? FileManager.default.contentsOfDirectory(atPath: path)) ?? []
            if files.isEmpty || files == ["untitled.md"] && (try? Data(contentsOf: first))?.isEmpty == true { forget(folder) } else { openUnsaved(folder: folder) }
        }
    }

    /// Asks where the text belongs and moves it there; `closing`: the window has no further use for it. `done(false)`: it stays unsaved.
    func askPlace(closing: Bool = false, _ done: @escaping (Bool) -> Void) {
        guard unsaved, ready, !placing, !closed, let folder else { done(false); return }
        placing = true
        let page = web
        func stop(_ why: String? = nil) {
            placing = false
            page.evaluateJavaScript("window.appResume?.()", completionHandler: nil)
            if let why, placeAnswer == nil { let a = NSAlert(); a.messageText = "The text was not saved."; a.informativeText = why; a.runModal() }
            if why != nil { failedPlace = why }
            done(false)
        }
        func write(_ then: @escaping (String, String) -> Void) {
            page.callAsyncJavaScript("return await window.appPlace()", arguments: [:], in: nil, in: .page) { r in
                guard case .success(let v) = r, let o = v as? [String: Any], let path = o["path"] as? String, let name = o["name"] as? String else {
                    stop("Its newest state could not be written to the folder it waits in. The studio says why."); return
                }
                then(path, name)
            }
        }
        write { [weak self] path, name in
            guard let self else { return }
            self.pickPlace(name) { place in
                guard let place else { stop(); return }
                page.evaluateJavaScript("document.body.inert = true", completionHandler: nil)          // what is typed from here on would stay behind
                write { path, _ in self.keep(path, at: place, from: folder, closing: closing, stop: { stop($0) }, done: done) }
            }
        }
    }

    private func pickPlace(_ name: String, _ done: @escaping (URL?) -> Void) {
        if let placeAnswer { done(placeAnswer(name)); return }
        guard let window else { done(nil); return }
        let panel = NSSavePanel()
        panel.nameFieldStringValue = name
        panel.isExtensionHidden = false
        panel.allowsOtherFileTypes = true
        if let type = UTType(filenameExtension: (name as NSString).pathExtension) { panel.allowedContentTypes = [type] }
        panel.message = "Pictures and tables you put in are saved beside the text."
        if let last = Settings.store.string(forKey: "studioLastFolder") { panel.directoryURL = URL(fileURLWithPath: last) }
        panel.beginSheetModal(for: window) { done($0 == .OK ? panel.url : nil) }
    }

    /// pdfmd copies; only the command line can, the page has no way out of its folder.
    private func keep(_ path: String, at place: URL, from folder: URL, closing: Bool, stop: @escaping (String?) -> Void, done: @escaping (Bool) -> Void) {
        // the system's panel has asked about a file that is there already
        let body = (try? JSONSerialization.data(withJSONObject: ["path": path, "file": place.path, "replace": true])).flatMap { String(data: $0, encoding: .utf8) } ?? "{}"
        let command = serveCommand, wait = Settings.number("studioSaveTimeout")
        DispatchQueue.global().async {
            let told = PdfmdTool.tell("--api POST /api/unsaved", [body], command: command, folder: folder, timeout: wait)
            var answer: [String: Any] = [:]
            if let start = told.said.firstIndex(of: "{"), let end = told.said.lastIndex(of: "}"), start < end {
                answer = (try? JSONSerialization.jsonObject(with: Data(told.said[start...end].utf8))) as? [String: Any] ?? [:]
            }
            DispatchQueue.main.async { [weak self] in
                guard let self, !self.closed else { done(false); return }
                guard told.done, let home = answer["folder"] as? String, let file = answer["file"] as? String, let names = answer["names"] as? [String: String] else {
                    stop(answer["error"] as? String ?? (told.said.isEmpty ? "pdfmd did not answer." : told.said)); return
                }
                let project = URL(fileURLWithPath: home)
                self.savedAt = project.appendingPathComponent(file)
                self.placing = false
                Settings.store.set(project.path, forKey: "studioLastFolder")
                if closing { self.leave { done(true) }; return }
                if let other = Self.all.first(where: { $0 !== self && $0.folder?.standardizedFileURL == project.standardizedFileURL }) {
                    other.showWindow(nil); other.window?.makeKeyAndOrderFront(nil)
                    other.openInPage(file)
                    self.leave { done(true) }
                    return
                }
                Self.forget(folder)
                self.moving = Move(names: names, server: self.server, folder: folder)
                self.unsaved = false
                self.folder = project
                self.startAgain()
                self.whenReady(done)
            }
        }
    }

    /// The folder of a text goes, at once when its page can say so to its server; the answer is not waited for longer than for a last save.
    static func takeAway(_ page: WKWebView, _ folder: URL, _ done: @escaping () -> Void) {
        forget(folder)
        var open = true
        let once = { if open { open = false; done() } }
        DispatchQueue.main.asyncAfter(deadline: .now() + max(1, Settings.number("studioSaveTimeout"))) { once() }
        page.callAsyncJavaScript("return await window.api.dropUnsaved()", arguments: [:], in: nil, in: .page) { _ in _ = page; once() }
    }

    /// The window closes and the folder goes with it.
    private func leave(_ done: @escaping () -> Void) {
        guard let folder else { window?.close(); done(); return }
        Self.takeAway(web, folder) { [weak self] in self?.window?.close(); done() }
    }

    /// Closing the window, or quitting: asks when there is something to lose. `done(true)`: the window is gone.
    func settleUnsaved(_ done: @escaping (Bool) -> Void) {
        guard ready, folder != nil else {              // still starting, or its server did not: nothing was typed here, and a text from before waits for the next start
            window?.close(); done(true); return
        }
        guard !settling, !placing else { done(false); return }
        settling = true
        askDirty { [weak self] dirty in
            guard let self, !self.closed else { done(true); return }
            self.settling = false
            switch dirty ? self.askQuit() : .discard {
            case .cancel: done(false)
            case .discard: self.leave { done(true) }
            case .save: self.askPlace(closing: true, done)
            }
        }
    }

    /// The text when it is all there is, for a plain window; nil: pictures or other files came with it, or the page does not answer.
    func onlyText(_ done: @escaping (String?) -> Void) {
        web.callAsyncJavaScript("return await window.appOnlyText()", arguments: [:], in: nil, in: .page) { r in
            if case .success(let v) = r { done(v as? String) } else { done(nil) }
        }
    }

    /// Back in a plain window: the folder is not needed any more.
    func handedBack() { leave {} }
}
