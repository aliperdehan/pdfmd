import Cocoa

/// One run of pdfmd on a file: the command that `PdfmdTool` found, in a login shell (so that pandoc, the TeX tools and the author's
/// own PATH are there, which an app started from the Dock does not have), in the file's folder. The file and the extra words are
/// handed over as arguments of the shell, never spliced into the script, so a path with a quote in it stays a path.
enum PdfmdBuild {
    struct Result {
        var status: Int32 = 0
        var output = ""
        var made: URL?            // the file pdfmd says it wrote
        var record: Record?       // pdfmd's own record of the build, when it was asked for one and gave it
        var seconds = 0.0
        var timedOut = false
        var couldNotStart: String?
        /// The record decides where there is one: `--exit-degraded` ends a build that made its PDF with status 3.
        var ok: Bool { !timedOut && couldNotStart == nil && (record.map { !$0.failed } ?? (status == 0)) }
    }

    /// A place in a text: the file (a file of `parts/`, or the document itself) and the line, 1 = the first.
    struct Place {
        let file: URL
        let line: Int
    }

    /// What a window needs of the record that `pdfmd --json` writes as one line on stdout. Which sentence stands for an error is pdfmd's
    /// choice (`error.summary`, 3.35.101); an older pdfmd has the whole message only, and then its first line is taken.
    struct Record {
        var failed = false
        var sentence: String?   // of the error, or of what is worth a look in a build that made its PDF (`notice`, 3.35.102)
        var message: String?
        var fix: String?
        var output: URL?
        var place: Place?
    }

    /// The first pdfmd whose `--json` describes a build.
    static let recordSince = "3.34.207"
    /// `--whole FILE`: the document that a part belongs to.
    static let wholeSince = "3.35.105"

    /// The record in what came on stdout, and what else was there (a login shell may print words of its own). Paths can be absolute, `~/...` or
    /// relative to the folder pdfmd ran in, whichever `json-paths` says.
    static func record(_ data: Data, folder: URL) -> (record: Record, rest: Data)? {
        var lines = data.split(separator: UInt8(ascii: "\n"))
        guard let at = lines.lastIndex(where: { $0.first == UInt8(ascii: "{") }),
              let object = (try? JSONSerialization.jsonObject(with: Data(lines[at]))) as? [String: Any], object["api"] != nil else { return nil }
        lines.remove(at: at)
        func locate(_ path: Any?) -> URL? {
            guard let path = path as? String, !path.isEmpty else { return nil }
            let full = (path as NSString).expandingTildeInPath
            return (full.hasPrefix("/") ? URL(fileURLWithPath: full) : folder.appendingPathComponent(full)).standardizedFileURL
        }
        var found = Record()
        if let error = object["error"] as? [String: Any] {
            found.failed = true
            found.message = error["message"] as? String
            found.sentence = error["summary"] as? String ?? found.message?.split(whereSeparator: \.isNewline).first.map(String.init)
            found.fix = error["fix"] as? String
        }
        let outputs = object["outputs"] as? [[String: Any]] ?? []
        found.output = locate((outputs.first { $0["format"] as? String == "pdf" } ?? outputs.first)?["path"])
        // a failure is where the first located warning is; a build that another engine had to make says so, and where, in its notice
        let notice = object["notice"] as? [String: Any]
        if !found.failed { found.sentence = notice?["summary"] as? String }
        for warning in found.failed ? object["warnings"] as? [[String: Any]] ?? [] : [notice ?? [:]] {
            if let line = warning["line"] as? Int, line > 0, let file = locate(warning["source"]) { found.place = Place(file: file, line: line); break }
        }
        return (found, Data(lines.joined(separator: [UInt8(ascii: "\n")])))
    }

    /// The file named by pdfmd's own report line, `OK    a.md > a.pdf  in 18.7 s  (lualatex)`. The name is beside the source the line names,
    /// which is not always the file that was built: a file of `parts/` is built as part of `../report.md`, and the line says
    /// `OK    ../report.md > report.results.pdf`, so the PDF is in the folder above. Looked for there first, then in the folder it ran in;
    /// without a line, the same name with `.pdf` if that exists.
    static func madeFile(output: String, source: URL) -> URL? {
        let folder = source.deletingLastPathComponent()
        var named: (source: String, output: String)?
        for line in output.split(whereSeparator: \.isNewline) {
            guard line.hasPrefix("OK"), let range = line.range(of: " > ") else { continue }
            var rest = line[range.upperBound...]
            if let end = rest.range(of: #"\s+in \d"#, options: .regularExpression) { rest = rest[..<end.lowerBound] }
            let name = rest.trimmingCharacters(in: .whitespaces)
            if !name.isEmpty { named = (line[line.index(line.startIndex, offsetBy: 2)..<range.lowerBound].trimmingCharacters(in: .whitespaces), name) }
        }
        if let named {
            func resolve(_ path: String, in base: URL) -> URL { path.hasPrefix("/") ? URL(fileURLWithPath: path) : URL(fileURLWithPath: path, relativeTo: base).standardizedFileURL }
            let beside = named.source.isEmpty ? folder : resolve(named.source, in: folder).deletingLastPathComponent()
            for base in [beside, folder] {
                let url = resolve(named.output, in: base)
                if FileManager.default.fileExists(atPath: url.path) { return url }
            }
        }
        let same = source.deletingPathExtension().appendingPathExtension("pdf")
        return FileManager.default.fileExists(atPath: same.path) ? same : nil
    }

    /// Starts the build; `output` gets pieces of what pdfmd prints while it runs, `done` the result. Both are called on the main thread.
    /// With `asksRecord` pdfmd runs with `--json`: its lines come on stderr as before and the record on stdout. A program that gives no record
    /// all the same is read as before, by its `OK` line.
    @discardableResult
    static func run(command: String, arguments: String, file: URL, extra: [String] = [], asksRecord: Bool = false, timeout: Double, output: @escaping (String) -> Void,
                    done: @escaping (Result) -> Void) -> Process {
        let p = Process()
        p.executableURL = URL(fileURLWithPath: "/bin/zsh")
        // `extra` (an export's `-t docx -o OUT`) follows the file as arguments of the shell, never inside the script: a path with a quote stays a path
        p.arguments = ["-lic", #"eval "$PDFMD_CMD $PDFMD_ARGS \"\$@\"""#, "pdfmd", file.path] + extra
        var env = ProcessInfo.processInfo.environment
        env["PDFMD_CMD"] = command
        env["PDFMD_ARGS"] = asksRecord ? "--json " + arguments : arguments
        p.environment = env
        p.currentDirectoryURL = file.deletingLastPathComponent()
        let pipe = Pipe()
        let recordPipe = asksRecord ? Pipe() : nil
        p.standardOutput = recordPipe ?? pipe
        p.standardError = pipe
        p.standardInput = FileHandle.nullDevice
        let lock = NSLock()
        var collected = Data(), reported = Data()
        var timedOut = false
        let drained = DispatchSemaphore(value: 0), recordDrained = DispatchSemaphore(value: 0)
        let configuredGrace = Settings.number("buildStopGrace")
        let grace = configuredGrace.isFinite && configuredGrace > 0 ? configuredGrace : Settings.items.first { $0.key == "buildStopGrace" }!.value
        let started = Date()
        pipe.fileHandleForReading.readabilityHandler = { handle in
            let chunk = handle.availableData
            guard !chunk.isEmpty else { drained.signal(); return }
            lock.lock(); collected.append(chunk); lock.unlock()
            let text = String(decoding: chunk, as: UTF8.self)
            DispatchQueue.main.async { output(text) }
        }
        recordPipe?.fileHandleForReading.readabilityHandler = { handle in
            let chunk = handle.availableData
            guard !chunk.isEmpty else { recordDrained.signal(); return }
            lock.lock(); reported.append(chunk); lock.unlock()
        }
        p.terminationHandler = { proc in
            let deadline = DispatchTime.now() + grace   // one wait for both
            _ = drained.wait(timeout: deadline)
            if recordPipe != nil { _ = recordDrained.wait(timeout: deadline) }
            for handle in [pipe.fileHandleForReading, recordPipe?.fileHandleForReading].compactMap({ $0 }) {
                handle.readabilityHandler = nil
                try? handle.close()
            }
            lock.lock(); let all = collected, onStdout = reported, stopped = timedOut; lock.unlock()
            let read = record(onStdout, folder: file.deletingLastPathComponent())
            let rest = String(decoding: read?.rest ?? onStdout, as: UTF8.self)
            let text = String(decoding: all, as: UTF8.self) + rest
            var result = Result(status: proc.terminationStatus, output: text, record: read?.record, seconds: Date().timeIntervalSince(started), timedOut: stopped)
            if result.ok {
                let named = result.record?.output.flatMap { FileManager.default.fileExists(atPath: $0.path) ? $0 : nil }
                result.made = named ?? madeFile(output: text, source: file)
            }
            DispatchQueue.main.async {
                if !rest.isEmpty { output(rest) }
                done(result)
            }
        }
        do {
            try p.run()
        } catch {
            DispatchQueue.main.async { done(Result(status: -1, couldNotStart: "\(error.localizedDescription)")) }
            return p
        }
        if timeout > 0 {
            DispatchQueue.global().asyncAfter(deadline: .now() + timeout) {
                guard p.isRunning else { return }
                lock.lock(); timedOut = true; lock.unlock()
                killTree(p.processIdentifier, grace: grace)
            }
        }
        return p
    }

    /// The process and everything it started (a build runs python, pandoc and lualatex below the shell), the newest first.
    static func killTree(_ pid: pid_t, grace: Double? = nil) {
        func children(of pid: pid_t) -> [pid_t] {
            let p = Process()
            p.executableURL = URL(fileURLWithPath: "/usr/bin/pgrep")
            p.arguments = ["-P", String(pid)]
            let pipe = Pipe()
            p.standardOutput = pipe
            p.standardError = FileHandle.nullDevice
            guard (try? p.run()) != nil else { return [] }
            let data = pipe.fileHandleForReading.readDataToEndOfFile()
            p.waitUntilExit()
            return String(decoding: data, as: UTF8.self).split(whereSeparator: \.isNewline).compactMap { pid_t($0) }
        }
        func order(_ pid: pid_t) -> [pid_t] { children(of: pid).flatMap(order) + [pid] }
        // A PID may have been reused by the time the grace expires: compare its birth time before signalling again.
        func birth(_ pid: pid_t) -> (UInt64, UInt64)? {
            var info = proc_bsdinfo()
            guard proc_pidinfo(pid, PROC_PIDTBSDINFO, 0, &info, Int32(MemoryLayout<proc_bsdinfo>.size)) > 0 else { return nil }
            return (info.pbi_start_tvsec, info.pbi_start_tvusec)
        }
        let targets = order(pid).map { ($0, birth($0)) }
        for (target, _) in targets { kill(target, SIGTERM) }
        if let grace {
            DispatchQueue.global().asyncAfter(deadline: .now() + grace) {
                for (target, original) in targets {
                    if let original, let current = birth(target), original == current { kill(target, SIGKILL) }
                }
            }
        }
    }

    /// A pdfmd that is already rebuilding this file on every save (`pdfmd -w FILE`, or the watcher that `pdfmd --edit --editor` starts):
    /// building again beside it would run two TeX builds on the same files. The command line of the process, or nil.
    static func watcher(for file: URL, listing: String? = nil) -> String? {
        if let listing {
            for line in listing.split(whereSeparator: \.isNewline) {
                let args = line.split(whereSeparator: \.isWhitespace).map(String.init)
                if BuildWatcher.matches(args, directory: file.deletingLastPathComponent(), file: file) { return String(line) }
            }
            return nil
        }
        return BuildWatcher.find(file)
    }
}

/// The build log: what pdfmd printed, in a small window of its own that does not take the keyboard from the editor.
final class BuildLogWindow {
    let panel: NSPanel
    private let text = NSTextView()

    init() {
        panel = NSPanel(contentRect: NSRect(x: 0, y: 0, width: 640, height: 320),
                        styleMask: [.titled, .closable, .resizable, .utilityWindow], backing: .buffered, defer: true)
        panel.isReleasedWhenClosed = false
        panel.becomesKeyOnlyIfNeeded = true
        panel.hidesOnDeactivate = false
        if !Settings.checking { panel.setFrameAutosaveName("pdfmdedit.buildlog") }
        let scroll = NSScrollView(frame: panel.contentView!.bounds)
        scroll.autoresizingMask = [.width, .height]
        scroll.hasVerticalScroller = true
        text.isEditable = false
        text.isRichText = false
        text.font = .monospacedSystemFont(ofSize: 11, weight: .regular)
        text.textContainerInset = NSSize(width: 6, height: 6)
        text.autoresizingMask = [.width]
        text.isVerticallyResizable = true
        text.textContainer?.widthTracksTextView = true
        scroll.documentView = text
        panel.contentView = scroll
    }

    var string: String { text.string }

    func reset(title: String, header: String) {
        panel.title = title
        text.string = header
    }

    func append(_ piece: String) {
        text.textStorage?.append(NSAttributedString(string: piece, attributes: [
            .font: NSFont.monospacedSystemFont(ofSize: 11, weight: .regular), .foregroundColor: NSColor.labelColor]))
        text.scrollToEndOfDocument(nil)
    }

    func show() { panel.orderFront(nil) }
}

/// What Build does in an editor window: save the file, run pdfmd on it, and show the PDF it made. One build at a time; a Build asked for
/// while one runs is remembered and starts when that one ends (the text may have changed since).
final class BuildController: NSObject {
    weak var owner: EditorWindowController?
    private(set) var running = false { didSet { owner?.bar.refresh() } }
    private var stopping = false
    private var queued: Bool?       // the build asked for while one runs, and whether it is of the whole document
    private(set) var builds = 0
    private(set) var lastResult: PdfmdBuild.Result?
    private var process: Process?
    private var showsBuildStatus = false
    let log = BuildLogWindow()

    /// For the self-test: a replacement for "the pdfmd that was found" and for what happens to the PDF.
    var commandOverride: String?
    var onFinished: ((PdfmdBuild.Result) -> Void)?
    var displayWindows = true   // false in the self-test: a window made by hand and never shown

    private var editorDocument: EditorDocument? { owner?.document as? EditorDocument }

    private func say(_ s: String, status: Bool = true) {
        owner?.say(s)
        showsBuildStatus = status && !s.isEmpty
    }

    /// The text was edited: a "built in 3 s" is about the old text, a failure stays until the next build.
    func textEdited() {
        guard showsBuildStatus, lastResult?.ok != false, !running else { return }
        say("", status: false)
    }

    // MARK: asking for a build

    /// Builds this file, a part of a longer document alone; with `whole` all of the document it is a part of. pdfmd knows which one that is.
    func request(whole: Bool = false) {
        guard let doc = editorDocument else { return }
        if owner?.exporter.running == true {
            say("Exporting… build when it ends", status: false)
            NSSound.beep()
            return
        }
        if running {
            if stopping { return }
            queued = whole
            say("Building… (the next build is queued)")
            return
        }
        if doc.fileURL == nil || doc.isDocumentEdited {
            let after = whole ? #selector(wholeDocument(_:didSave:contextInfo:)) : #selector(document(_:didSave:contextInfo:))
            doc.save(withDelegate: self, didSave: after, contextInfo: nil)   // asks where, if untitled
        } else {
            start(whole: whole)
        }
    }

    @objc func document(_ doc: NSDocument, didSave: Bool, contextInfo: UnsafeMutableRawPointer?) {
        if didSave { start(whole: false) }
    }

    @objc func wholeDocument(_ doc: NSDocument, didSave: Bool, contextInfo: UnsafeMutableRawPointer?) {
        if didSave { start(whole: true) }
    }

    private func start(whole: Bool) {
        guard let doc = editorDocument, let url = doc.fileURL else { return }
        if !whole, !Settings.flag("buildWhenWatched"), let other = PdfmdBuild.watcher(for: url) {
            say("Saved. pdfmd is watching this file and rebuilds it by itself")
            log.reset(title: "Build log: \(url.lastPathComponent)", header: "Saved. Not building: this pdfmd is already rebuilding the file on every save:\n\(other)\n(Settings > Build > Build although pdfmd is watching)\n")
            return
        }
        running = true
        say(whole ? "Building the whole document…" : "Building…")
        owner?.strip.hide()   // what it says is about the build before
        log.reset(title: "Build log: \(url.lastPathComponent)", header: "")
        let override = commandOverride
        DispatchQueue.global().async { [weak self] in
            // the first answer starts a shell: not on the main thread
            let found = override == nil ? PdfmdTool.cachedResolve() : nil
            let command = override ?? found?.best?.command
            let failed = found?.failedCommand
            let asksRecord = found?.best.map { !PdfmdTool.newer(PdfmdBuild.recordSince, than: $0.version) } ?? true
            let tooOld = whole ? found?.best.flatMap { PdfmdTool.newer(PdfmdBuild.wholeSince, than: $0.version) ? $0.version : nil } : nil
            DispatchQueue.main.async { self?.launch(command: command, asksRecord: asksRecord, failed: failed, tooOld: tooOld, file: url, whole: whole) }
        }
    }

    private func launch(command: String?, asksRecord: Bool, failed: String?, tooOld: String?, file: URL, whole: Bool) {
        if let tooOld {
            var r = PdfmdBuild.Result(status: -1)
            r.couldNotStart = "Building the whole document from here needs pdfmd \(PdfmdBuild.wholeSince) or newer (this one is \(tooOld))"
            finish(r, file: file)
            return
        }
        guard let command else {
            var r = PdfmdBuild.Result(status: -1)
            r.couldNotStart = failed.map { "the pdfmd command in Settings does not answer: \($0)" }
                ?? "pdfmd was not found (name its command in Settings, General)"
            finish(r, file: file)
            return
        }
        if stopping { finish(PdfmdBuild.Result(status: -1), file: file); return }
        let words = Settings.string("buildArguments").trimmingCharacters(in: .whitespacesAndNewlines)
        log.append("$ \(command) \(asksRecord ? "--json " : "")\(words) \(file.lastPathComponent)\(whole ? " --whole" : "")\n")
        process = PdfmdBuild.run(command: command, arguments: words, file: file, extra: whole ? ["--whole"] : [], asksRecord: asksRecord, timeout: Settings.number("buildTimeout"),
                                 output: { [weak self] in self?.log.append($0) }, done: { [weak self] in self?.finish($0, file: file) })
    }

    /// Ends the build that runs, with everything it started; one that was asked for meanwhile is forgotten.
    func stop() {
        guard running, !stopping else { return }
        stopping = true
        queued = nil
        say("Stopping…")
        guard let process else { return }         // pdfmd is still being looked for: `launch` ends it
        let pid = process.processIdentifier, set = Settings.number("buildStopGrace")
        DispatchQueue.global().async { PdfmdBuild.killTree(pid, grace: set > 0 ? set : Settings.items.first { $0.key == "buildStopGrace" }!.value) }
    }

    // MARK: the end

    private func finish(_ r: PdfmdBuild.Result, file: URL) {
        let stopped = stopping && !r.ok
        stopping = false
        running = false
        process = nil
        builds += 1
        lastResult = r
        let seconds = String(format: "%.1f", r.seconds)
        if r.ok {
            let name = r.made?.lastPathComponent
            say(name.map { "Built \($0) in \(seconds) s" } ?? "Built in \(seconds) s")
            if let made = r.made { showMade(made) }
            if let notice = r.record?.sentence { owner?.strip.show(notice, tint: .systemOrange, actions: actions(r, file: file)) }
        } else if stopped {
            say("Build stopped")
            log.append("\nStopped.\n")
        } else {
            say("Build failed")
            if let problem = r.couldNotStart { log.append(problem + "\n") }
            if r.timedOut { log.append("\nStopped: the build ran for more than \(Settings.int("buildTimeout")) s (Settings > Build).\n") }
            showProblem(r, file: file)
        }
        owner?.sidebar.server?.refresh()        // the PDF may be new in the list
        onFinished?(r)
        if let whole = queued {
            queued = nil
            request(whole: whole)
        }
    }

    /// A failed build, in the strip under the text: what went wrong in one sentence, the line when pdfmd knows it, the log on request.
    private func showProblem(_ r: PdfmdBuild.Result, file: URL) {
        var text: String
        if r.timedOut {
            text = "The build was stopped after \(Settings.int("buildTimeout")) s."
        } else if let why = r.couldNotStart ?? r.record?.sentence {
            text = "The PDF was not built. " + why
        } else {
            text = "The PDF was not built (exit status \(r.status))."
        }
        if let fix = r.record?.fix { text += "  Try: \(fix)" }
        owner?.strip.show(text, whole: r.record?.message, actions: actions(r, file: file))
    }

    /// The way to the place and to the log.
    private func actions(_ r: PdfmdBuild.Result, file: URL) -> [NoticeStrip.Action] {
        var actions: [NoticeStrip.Action] = []
        if !r.timedOut, let place = r.record?.place {
            let here = place.file.resolvingSymlinksInPath().standardizedFileURL == file.resolvingSymlinksInPath().standardizedFileURL
            actions.append(.init(title: "Go to Line \(place.line)" + (here ? "" : " of \(place.file.lastPathComponent)")) { [weak self] in
                if here { self?.owner?.goTo(line: place.line) } else { self?.open(place) }
            })
        }
        actions.append(.init(title: "Show Log") { [weak self] in self?.showLog() })
        return actions
    }

    /// The error is in another file (a file of `parts/`): its own window, at the line.
    private func open(_ place: PdfmdBuild.Place) {
        let show = displayWindows
        NSDocumentController.shared.openDocument(withContentsOf: place.file, display: show) { doc, _, error in
            if let error { NSApp.presentError(error); return }
            if let doc, doc.windowControllers.isEmpty { doc.makeWindowControllers() }
            (doc as? EditorDocument)?.controller?.goTo(line: place.line)
        }
    }

    /// The file that was made: an open window of it shows it again (once: nothing happens when the automatic reload was quicker),
    /// otherwise it is opened, if the setting says so, and the keyboard stays in the editor.
    private func showMade(_ made: URL) {
        if made.pathExtension.lowercased() == "pdf", let studio = owner?.studio, studio.isShown {
            studio.showBuilt(made)   // the pane beside the text shows it: no window of its own
            return
        }
        let target = made.resolvingSymlinksInPath().standardizedFileURL
        let controller = NSDocumentController.shared
        if let open = controller.documents.first(where: { $0.fileURL?.resolvingSymlinksInPath().standardizedFileURL == target }) as? PDFViewerDocument {
            open.reloadIfChanged()
            return
        }
        guard made.pathExtension.lowercased() == "pdf", Settings.flag("buildOpensPDF") else { return }
        let editor = owner?.window
        let show = displayWindows
        controller.openDocument(withContentsOf: made, display: show) { doc, _, error in
            if let error { NSApp.presentError(error); return }
            if !show { if let doc, doc.windowControllers.isEmpty { doc.makeWindowControllers() }; return }
            editor?.makeKeyAndOrderFront(nil)
        }
    }

    func showLog() { if displayWindows { log.show() } }
    var hasLog: Bool { !log.string.isEmpty }
}
