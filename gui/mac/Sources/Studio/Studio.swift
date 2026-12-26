import Cocoa
import PDFKit
import WebKit

/// Words as a shell reads them (quotes and backslashes, a leading `~`), for the settings that hold extra command-line words.
func shellWords(_ text: String) -> [String] {
    var words: [String] = []
    var current = ""
    var quote: Character?
    var started = false
    var escaped = false
    for ch in text {
        if escaped { current.append(ch); escaped = false; continue }
        if ch == "\\" && quote != "'" { escaped = true; started = true; continue }
        if let q = quote {
            if ch == q { quote = nil } else { current.append(ch) }
        } else if ch == "'" || ch == "\"" {
            quote = ch; started = true
        } else if ch == " " || ch == "\t" || ch == "\n" {
            if started { words.append(current); current = ""; started = false }
        } else {
            current.append(ch); started = true
        }
    }
    if started { words.append(current) }
    return words.map { $0.hasPrefix("~") ? ($0 as NSString).expandingTildeInPath : $0 }
}

/// Markdown to a web page for the preview: pandoc run directly on the text of the window (saved or not), about a tenth of a second for a
/// page, where pdfmd's own HTML takes three seconds (Python's start-up and its discovery) and a PDF twenty. It is a preview: pandoc's
/// own Markdown, no pdfmd defaults, filters or fonts. Math is MathML, which WebKit draws itself.
enum HTMLRender {
    struct Output {
        var file: URL?
        var error = ""
        var seconds = 0.0
    }

    static let builtInStyle = """
    :root { color-scheme: light dark; }
    body { font: 16px/1.55 -apple-system, "SF Pro Text", "Helvetica Neue", sans-serif; max-width: 46rem; margin: 2rem auto; padding: 0 1.4rem 4rem; }
    h1, h2, h3, h4 { line-height: 1.25; margin-top: 1.6em; }
    code, pre, kbd { font-family: ui-monospace, "JetBrains Mono", Menlo, monospace; font-size: 0.88em; }
    pre { background: color-mix(in srgb, currentColor 7%, transparent); padding: .7em 1em; border-radius: 6px; overflow-x: auto; }
    :not(pre) > code { background: color-mix(in srgb, currentColor 8%, transparent); padding: .1em .3em; border-radius: 4px; }
    table { border-collapse: collapse; margin: 1em 0; }
    th, td { border: 1px solid color-mix(in srgb, currentColor 30%, transparent); padding: .3em .7em; }
    img, svg { max-width: 100%; height: auto; }
    blockquote { border-left: 3px solid color-mix(in srgb, currentColor 35%, transparent); margin-left: 0; padding-left: 1em; opacity: .85; }
    hr { border: 0; border-top: 1px solid color-mix(in srgb, currentColor 25%, transparent); }
    header#title-block-header h1.title { margin-top: 0; }
    """

    private static var mathFlags: [String: String] = [:]
    private static let mathLock = NSLock()

    /// MathML for the formulas: `--math-method=mathml` in a recent pandoc, `--mathml` in an older one (a recent one warns about it on every run).
    static func mathFlag(_ pandoc: String) -> String {
        mathLock.lock(); defer { mathLock.unlock() }
        if let known = mathFlags[pandoc] { return known }
        let p = Process()
        p.executableURL = URL(fileURLWithPath: pandoc)
        p.arguments = ["--help"]
        let pipe = Pipe()
        p.standardOutput = pipe
        p.standardError = FileHandle.nullDevice
        var flag = "--mathml"
        if (try? p.run()) != nil {
            let help = String(decoding: pipe.fileHandleForReading.readDataToEndOfFile(), as: UTF8.self)
            p.waitUntilExit()
            if help.contains("--math-method") { flag = "--math-method=mathml" }
        }
        mathFlags[pandoc] = flag
        return flag
    }

    /// Renders on a background queue; `done` runs on the main thread.
    static func render(_ text: String, source: URL?, name: String, colours: String = "", cache: PreviewCache, done: @escaping (Output) -> Void) {
        DispatchQueue.global(qos: .userInitiated).async {
            let started = Date()
            var out = Output()
            defer { out.seconds = Date().timeIntervalSince(started); DispatchQueue.main.async { done(out) } }
            guard let pandoc = PdfmdTool.pandoc() else {
                out.error = "pandoc was not found (install it, or name it in Settings > Studio)"
                return
            }
            var head = "<style>\n\(builtInStyle)\n\(colours)</style>\n"
            if let base = source?.deletingLastPathComponent() {
                head = "<base href=\"\(base.absoluteString.hasSuffix("/") ? base.absoluteString : base.absoluteString + "/")\">\n" + head
            }
            let css = Settings.string("htmlPreviewCSS").trimmingCharacters(in: .whitespacesAndNewlines)
            if !css.isEmpty, let extra = try? String(contentsOfFile: (css as NSString).expandingTildeInPath, encoding: .utf8) {
                head += "<style>\n\(extra)\n</style>\n"
            }
            let headFile: URL
            do {
                guard let written = try cache.write(Data(head.utf8), named: "head.html") else { return }
                headFile = written
            } catch { out.error = "cannot write the preview header: \(error.localizedDescription)"; return }

            let p = Process()
            p.executableURL = URL(fileURLWithPath: pandoc)
            p.arguments = ["-f", "markdown", "-t", "html5", "-s", mathFlag(pandoc), "--wrap=none", "--metadata", "pagetitle=\(name)",
                           "-H", headFile.path] + shellWords(Settings.string("htmlPreviewArguments"))
            if let folder = source?.deletingLastPathComponent() { p.currentDirectoryURL = folder }
            let inPipe = Pipe(), outPipe = Pipe(), errPipe = Pipe()
            p.standardInput = inPipe
            p.standardOutput = outPipe
            p.standardError = errPipe
            do { try p.run() } catch { out.error = "cannot run pandoc: \(error.localizedDescription)"; return }
            let group = DispatchGroup()
            var html = Data(), err = Data()
            group.enter(); DispatchQueue.global().async { html = outPipe.fileHandleForReading.readDataToEndOfFile(); group.leave() }
            group.enter(); DispatchQueue.global().async { err = errPipe.fileHandleForReading.readDataToEndOfFile(); group.leave() }
            DispatchQueue.global().async { inPipe.fileHandleForWriting.write(Data(text.utf8)); try? inPipe.fileHandleForWriting.close() }
            let limit = Settings.number("studioRenderTimeout")
            var timedOut = false
            if limit > 0 {
                DispatchQueue.global().asyncAfter(deadline: .now() + limit) { if p.isRunning { timedOut = true; p.terminate() } }
            }
            p.waitUntilExit()
            group.wait()
            if timedOut { out.error = "pandoc was stopped after \(Int(limit)) s (Settings > Studio)"; return }
            guard p.terminationStatus == 0 else {
                out.error = String(decoding: err, as: UTF8.self).trimmingCharacters(in: .whitespacesAndNewlines)
                if out.error.isEmpty { out.error = "pandoc exited with status \(p.terminationStatus)" }
                return
            }
            do { out.file = try cache.write(html, named: "preview.html") }
            catch { out.error = "cannot write the preview: \(error.localizedDescription)"; return }
            let warnings = String(decoding: err, as: UTF8.self).trimmingCharacters(in: .whitespacesAndNewlines)
            if !warnings.isEmpty { out.error = warnings }   // a warning: the page is there all the same
        }
    }
}

/// The pane beside the editor's text: a switch (Live | PDF), a status line, and the live view, pandoc's page or the PDF below.
final class PreviewPane: NSView {
    let modes = NSSegmentedControl(labels: ["Live", "PDF"], trackingMode: .selectOne, target: nil, action: nil)
    let status = NSTextField(labelWithString: "")
    let html = HTMLPageView(javaScript: false)
    /// The studio's page, while pdfmd serves the document's folder; it lies over `html`.
    var live: LiveView? { didSet { oldValue?.removeFromSuperview(); if let live { live.web.pageZoom = CGFloat(html.zoom); addSubview(live, positioned: .above, relativeTo: html); needsLayout = true } } }
    let pdf = PDFView()
    let noPDF = NSTextField(labelWithString: "")
    private let bar = NSView()
    static let barHeight: CGFloat = 30

    override init(frame: NSRect) {
        super.init(frame: frame)
        modes.segmentStyle = .rounded
        modes.controlSize = .small
        status.font = .systemFont(ofSize: 11)
        status.textColor = .secondaryLabelColor
        status.lineBreakMode = .byTruncatingTail
        status.alignment = .right
        noPDF.textColor = .secondaryLabelColor
        noPDF.alignment = .center
        pdf.backgroundColor = Palette.desk
        pdf.autoScales = true
        pdf.displayMode = .singlePageContinuous
        for v in [bar, html, pdf, noPDF] as [NSView] { addSubview(v) }
        bar.addSubview(modes)
        bar.addSubview(status)
    }

    required init?(coder: NSCoder) { fatalError("not used") }

    override func layout() {
        super.layout()
        let h = Self.barHeight
        bar.frame = NSRect(x: 0, y: bounds.height - h, width: bounds.width, height: h)
        modes.frame = NSRect(x: 8, y: 4, width: 110, height: 22)
        status.frame = NSRect(x: 126, y: 7, width: max(0, bounds.width - 134), height: 16)
        let body = NSRect(x: 0, y: 0, width: bounds.width, height: bounds.height - h)
        html.frame = body
        live?.frame = body
        pdf.frame = body
        noPDF.frame = NSRect(x: 0, y: body.midY - 10, width: body.width, height: 20)
    }

    /// Zoom In, Zoom Out and Actual Size while the pane has the keys: the page's; the PDF view has the first two itself.
    @objc func zoomIn(_ sender: Any?) { showPage(html.zoom + Settings.number("htmlZoomStepPercent") / 100) }
    @objc func zoomOut(_ sender: Any?) { showPage(html.zoom - Settings.number("htmlZoomStepPercent") / 100) }
    @objc func actualSize(_ sender: Any?) { if pdf.isHidden { showPage(1) } else { pdf.autoScales = true } }
    private func showPage(_ zoom: Double) {
        html.zoom = zoom
        live?.web.pageZoom = CGFloat(html.zoom)
    }

    func showMode(_ pdfMode: Bool, hasPDF: Bool) {
        modes.selectedSegment = pdfMode ? 1 : 0
        html.isHidden = pdfMode || live != nil
        live?.isHidden = pdfMode
        pdf.isHidden = !pdfMode || !hasPDF
        noPDF.isHidden = !pdfMode || hasPDF
    }
}

/// The result beside the text in the editor window: the live view or the PDF of the last build (⌘↩). The live view is the studio's page (`LiveView`), made by pdfmd from the text in
/// the window: it follows the typing after a pause and the text's first line, and marks what belongs together on both sides. A document without a file, one that is neither Markdown
/// nor CSV, and a Mac where `pdfmd --serve` does not run get pandoc's plain page instead, as before. A window without the pane is the plain editor; the setting
/// `startupWindow` says which one a new window is.
final class StudioController: NSObject {
    weak var owner: EditorWindowController?
    private(set) var pane: PreviewPane?
    /// By how much the window grew for the result, so that hiding it takes the same off again.
    private(set) var grewBy: CGFloat = 0
    private var pdfURL: URL?
    private var renderWork: DispatchWorkItem?
    private var scrollWork: DispatchWorkItem?
    private(set) var rendering = false
    private var closed = false
    private var again = false
    private var editedSinceRender = true
    private var observers: [NSObjectProtocol] = []
    let previewCache = PreviewCache()
    /// For the self-test.
    private(set) var renders = 0
    private(set) var lastOutput: HTMLRender.Output?
    /// The self-test of the plain page wants no server; the one of the live view turns it on.
    static var servesInChecks = false
    private var noServer: String?
    private var lineMarks: LineMarks?
    private var marks: LineMarks? {        // made when there is a window: the first call comes while the document is still being read
        if lineMarks == nil, let owner { lineMarks = LineMarks(owner.parts.textView) }
        return lineMarks
    }
    var marked: [NSRange] { marks?.ranges ?? [] }        // for the checks

    var isShown: Bool { pane != nil }
    var showsPDF: Bool { Settings.int("studioPaneMode") == 1 }

    private var editorDocument: EditorDocument? { owner?.document as? EditorDocument }
    private var source: URL? { editorDocument?.fileURL }

    // MARK: showing and hiding

    func toggle() { isShown ? hide() : show(growWindow: true) }

    /// What another tab of the window showed: the window has its size already.
    func take(shown: Bool, width: CGFloat, grewBy grown: CGFloat) {
        if shown, isShown {
            owner?.split.setResultWidth(width)
            applyMode()                 // Live or PDF may have been chosen in the other tab
        } else if shown {
            show(growWindow: false, width: width)
        } else if isShown {
            grewBy = 0
            hide()
        }
        grewBy = shown ? grown : 0
    }

    func show(growWindow: Bool, width wanted: CGFloat? = nil) {
        guard !isShown, let owner, let window = owner.window else { return }
        let pane = PreviewPane(frame: NSRect(x: 0, y: 0, width: 520, height: window.contentLayoutRect.height))
        self.pane = pane
        let width = wanted ?? Settings.number("studioPaneWidth")
        if growWindow, let screen = window.screen ?? NSScreen.main {
            var frame = window.frame
            let room = screen.visibleFrame.maxX - frame.maxX
            let grow = min(width, max(0, room))
            frame.size.width += grow
            window.setFrame(frame, display: false)
            grewBy = grow
        }
        owner.split.showResult(pane, width: width)      // where the window could not grow by all of it, the text gives the rest
        pane.modes.target = self
        pane.modes.action = #selector(modeChanged(_:))
        pane.html.onFileLink = { url in
            NSDocumentController.shared.openDocument(withContentsOf: url, display: true) { _, _, error in
                if let error { NSApp.presentError(error) }
            }
        }
        pane.html.linkBase = source?.deletingLastPathComponent()
        if let sibling = source?.deletingPathExtension().appendingPathExtension("pdf"), FileManager.default.fileExists(atPath: sibling.path) { pdfURL = sibling }
        takeLive()
        applyMode()
        window.makeFirstResponder(owner.parts.textView)
        owner.bar.refresh()
        watch()
    }

    func hide() {
        guard let owner, let window = owner.window, pane != nil else { return }
        renderWork?.cancel()
        for o in observers { NotificationCenter.default.removeObserver(o) }
        observers = []
        dropLive()
        owner.split.hideResult()
        var frame = window.frame
        frame.size.width = max(420, frame.size.width - grewBy)
        window.setFrame(frame, display: true)
        grewBy = 0
        self.pane = nil
        owner.bar.refresh()
        window.makeFirstResponder(owner.parts.textView)
    }

    func close() {
        closed = true
        renderWork?.cancel()
        scrollWork?.cancel()
        for o in observers { NotificationCenter.default.removeObserver(o) }
        observers = []
        dropLive()
        previewCache.close()
    }

    // MARK: following the text

    private func watch() {
        guard let owner else { return }
        let center = NotificationCenter.default
        observers.append(center.addObserver(forName: NSText.didChangeNotification, object: owner.parts.textView, queue: .main) { [weak self] _ in self?.textEdited() })
        let clip = owner.parts.scroll.contentView
        clip.postsBoundsChangedNotifications = true
        observers.append(center.addObserver(forName: NSView.boundsDidChangeNotification, object: clip, queue: .main) { [weak self] _ in self?.editorScrolled() })
        observers.append(center.addObserver(forName: NSTextView.didChangeSelectionNotification, object: owner.parts.textView, queue: .main) { [weak self] _ in
            guard let self, let tv = self.owner?.parts.textView, !self.editedSinceRender else { return }       // the page has an older text: its lines are others
            self.pane?.live?.select(tv.selectedRange())
        })
    }

    // MARK: the live view

    /// The document's folder and its name in it, when the page can show it.
    private var place: (folder: URL, path: String)? {
        guard noServer == nil, !Settings.checking || Self.servesInChecks, let source, ["md", "markdown", "csv"].contains(source.pathExtension.lowercased()) else { return nil }
        let folder = StudioServer.projectFolder(of: source), top = FolderServer.key(folder), file = source.resolvingSymlinksInPath().standardizedFileURL.path
        return file.hasPrefix(top + "/") ? (folder, String(file.dropFirst(top.count + 1))) : nil
    }

    private func takeLive() {
        guard let pane else { return }
        guard let place else { dropLive(); return }
        if let live = pane.live, FolderServer.key(live.folder) == FolderServer.key(place.folder) { return }
        dropLive()
        let live = LiveView(folder: place.folder)
        pane.live = live
        if !showsPDF { pane.status.stringValue = "Starting pdfmd…" }
        live.onMarks = { [weak self] ranges in self?.marks?.show(self?.editedSinceRender == false ? ranges : []) }
        live.onLine = { [weak self] line in self?.owner?.goTo(line: line) }
        live.onScroll = { [weak self] place in
            guard let self, let owner = self.owner, self.isShown, !self.showsPDF, Settings.flag("studioFollow") else { return }
            self.scrollWork?.cancel()
            owner.scroll(toPlace: place)
            self.led = self.firstLine()
        }
        live.onOpen = { [weak self] path in if let owner = self?.owner { SidebarController.open(place.folder.appendingPathComponent(path), beside: owner) } }
        live.onDrawn = { [weak self] _, problem in
            guard let self, !self.showsPDF else { return }
            self.renders += 1
            self.pane?.status.stringValue = problem           // nothing to say while all is well
            self.pane?.status.toolTip = problem
            if let tv = self.owner?.parts.textView, !self.editedSinceRender { self.pane?.live?.select(tv.selectedRange()) }
        }
        live.onFailure = { [weak self] why in
            guard let self else { return }
            self.noServer = why                 // for this window, until Reload: pandoc's own page is better than none
            DispatchQueue.main.async { self.dropLive(); self.applyMode() }
        }
    }

    private func dropLive() {
        marks?.show([])
        pane?.live?.close()
        pane?.live = nil
    }

    /// Another name or folder: another page, or none.
    func documentChanged() {
        guard isShown, !closed else { return }
        editedSinceRender = true
        led = nil
        if let sibling = source?.deletingPathExtension().appendingPathExtension("pdf"), FileManager.default.fileExists(atPath: sibling.path) { pdfURL = sibling }
        takeLive()
        applyMode()
    }

    func textEdited() {
        editedSinceRender = true
        marks?.show([])
        guard isShown else { return }
        if showsPDF { sayPDF(); return }
        renderWork?.cancel()
        let work = DispatchWorkItem { [weak self] in self?.render() }
        renderWork = work
        DispatchQueue.main.asyncAfter(deadline: .now() + .milliseconds(max(0, Settings.int("studioPreviewDelayMs"))), execute: work)
    }

    /// The preview shows the same part of the text as the editor: the same fraction of the way down (the heights differ, so it is near, not
    /// exact).
    private func editorFraction() -> Double? {
        guard let scroll = owner?.parts.scroll, let doc = scroll.documentView else { return nil }
        let room = doc.frame.height - scroll.contentView.bounds.height
        guard room > 1 else { return 0 }
        return min(1, max(0, Double(scroll.contentView.bounds.origin.y / room)))
    }

    private func editorScrolled() {
        guard isShown, !showsPDF, Settings.flag("studioFollow") else { return }
        scrollWork?.cancel()
        let work = DispatchWorkItem { [weak self] in
            guard let self else { return }
            if self.pane?.live != nil { self.followText() } else if let f = self.editorFraction() { self.pane?.html.scroll(toFraction: f) }
        }
        scrollWork = work
        DispatchQueue.main.asyncAfter(deadline: .now() + .milliseconds(max(0, Settings.int("studioScrollDelayMs"))), execute: work)
    }

    /// The first line on the screen after the live view had moved the text. While the text stands there (a line more or less: the rows get their real
    /// heights as they are drawn) it does not lead back.
    private var led: Int?

    func followText(anew: Bool = false) {
        if anew { led = nil }
        guard isShown, !showsPDF, Settings.flag("studioFollow"), let live = pane?.live, let line = firstLine() else { return }
        if let led, abs(line - led) <= 1 { return }
        led = nil
        live.follow(line)
    }

    /// The line at the top of the text's window (1 = the first), as the page counts them: by line feeds.
    private func firstLine() -> Int? {
        guard let tv = owner?.parts.textView, let text = tv.textStorage?.mutableString, let top = owner?.parts.highlighter?.visibleCharacters()?.location else { return nil }
        var n = 1, from = 0
        while from < top {
            let r = text.range(of: "\n", options: .literal, range: NSRange(location: from, length: top - from))
            if r.location == NSNotFound { break }
            n += 1; from = NSMaxRange(r)
        }
        return n
    }

    // MARK: HTML

    func render() {
        guard !closed, let owner, !showsPDF, isShown else { return }
        if let live = pane?.live, let place {
            editedSinceRender = false
            live.show(owner.currentString(), path: place.path)
            followText()        // after the text: another file starts at its top
            return
        }
        if rendering { again = true; return }
        rendering = true
        again = false
        editedSinceRender = false
        drawnColours = Palette.pageStyle()
        let name = owner.document?.displayName ?? "preview"
        let fraction = Settings.flag("studioFollow") ? editorFraction() : nil
        HTMLRender.render(owner.currentString(), source: source, name: name, colours: drawnColours, cache: previewCache) { [weak self] out in
            guard let self else { return }
            self.rendering = false
            guard !self.closed else { return }
            self.renders += 1
            self.lastOutput = out
            if let pane = self.pane {
                let first = out.error.split(separator: "\n").first.map(String.init) ?? ""
                if let file = out.file {
                    if pane.html.url == file { pane.html.reload(fraction: fraction) }
                    else { pane.html.load(file, readAccess: URL(fileURLWithPath: "/"), fraction: fraction) }
                    pane.status.stringValue = out.error.isEmpty ? "" : "warning: " + first
                } else {
                    pane.status.stringValue = "error: " + first   // the old page stays
                }
                pane.status.toolTip = out.error
            }
            if self.again { self.again = false; self.render() }
        }
    }

    private var drawnColours = ""

    /// Another theme or appearance: pandoc's page has its colours in it and is made again; the live view changes its own.
    func coloursChanged() {
        pane?.pdf.backgroundColor = Palette.desk
        if isShown, !showsPDF, pane?.live == nil, Palette.pageStyle() != drawnColours { render() }
    }

    /// View > Reload: the page is made again, or the PDF read again (another program may have built it).
    func reload() {
        if noServer != nil { noServer = nil; takeLive(); if !showsPDF { applyMode() } }       // a pdfmd that was installed or repaired since
        showsPDF ? (isShown ? loadPDF() : ()) : render()
    }

    // MARK: PDF

    /// A build made this PDF: the pane shows it (and switches to it).
    func showBuilt(_ url: URL) {
        pdfURL = url
        Settings.set("studioPaneMode", 1)
        applyMode()
    }

    /// The PDF that belongs to the text: of the last build, else the one beside the file.
    var printable: URL? {
        [pdfURL, source?.deletingPathExtension().appendingPathExtension("pdf")].compactMap { $0 }.first { FileManager.default.fileExists(atPath: $0.path) }
    }

    /// What stands where the PDF will be: that it is being made, or the key that makes it. Asked again when a build begins and ends.
    func sayNoPDF() {
        let key = Shortcuts.current().keys["file.build"] ?? ""
        pane?.noPDF.stringValue = owner?.builder.running == true ? "Building…" : "No PDF yet." + (key.isEmpty ? "" : " \(Shortcuts.label(key)) builds it.")
    }

    /// The PDF whose place in the pane is kept when it is read again.
    private var placed: URL?

    private func loadPDF() {
        sayNoPDF()
        guard let pane, let url = pdfURL, FileManager.default.fileExists(atPath: url.path), let doc = PDFDocument(url: url), doc.pageCount > 0 else {
            pane?.showMode(true, hasPDF: false)
            pane?.status.stringValue = ""
            return
        }
        var index = 0
        var point = CGPoint(x: 0, y: doc.page(at: 0)?.bounds(for: pane.pdf.displayBox).maxY ?? 0)     // the top: a PDF counts from the bottom
        if placed == url, let old = pane.pdf.document, let dest = pane.pdf.currentDestination, let page = dest.page {
            index = min(old.index(for: page), doc.pageCount - 1)
            point = dest.point
        }
        placed = url
        pane.showMode(true, hasPDF: true)
        pane.pdf.document = doc
        pane.pdf.autoScales = true
        pane.pdf.layoutDocumentView()
        if let page = doc.page(at: index) { pane.pdf.go(to: PDFDestination(page: page, at: point)) }
        sayPDF()
    }

    /// Which PDF this is, and whether the text went on since it was made.
    func sayPDF() {
        guard let pane, let url = pdfURL else { return }
        func made(_ u: URL?) -> Date? { u.flatMap { (try? FileManager.default.attributesOfItem(atPath: $0.path))?[.modificationDate] as? Date } }
        let older = editorDocument?.isDocumentEdited == true || (made(source).map { text in made(url).map { text > $0 } ?? false } ?? false)
        pane.status.stringValue = url.lastPathComponent + (older ? " is older than the text" : "")
        pane.status.toolTip = older ? "The text was changed after this PDF was built. Build makes it anew." : nil
    }

    @objc func modeChanged(_ sender: NSSegmentedControl) { setMode(pdf: sender.selectedSegment == 1) }

    func setMode(pdf: Bool) {
        Settings.set("studioPaneMode", pdf ? 1 : 0)
        applyMode()
    }

    private func applyMode() {
        guard let pane else { return }
        if showsPDF {
            loadPDF()
        } else {
            pane.showMode(false, hasPDF: pdfURL != nil)
            if renders == 0 || editedSinceRender || (pane.live == nil && pane.html.url == nil) { render() }
        }
    }
}
