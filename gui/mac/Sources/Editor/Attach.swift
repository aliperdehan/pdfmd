import Cocoa
import UniformTypeIdentifiers

/// Insert Image and Insert Table: the file comes from the system's panel. pdfmd's server says how the text names it (`POST /api/attach`): a file of the project is linked
/// where it is, another one is copied beside the document. `gui/web/js/attach.js` does the same for the studio; tests/fixtures/attach-cases.json holds the cases
/// both run (`--smoke-insert`).
enum Attach {
    static let images: [UTType] = [.png, .jpeg, .gif, .svg, .webP]
    static let tables: [UTType] = [.commaSeparatedText, .tabSeparatedText] + ["xlsx", "xlsm", "xls", "ods"].compactMap { UTType(filenameExtension: $0) }

    // MARK: what goes into the text

    /// A selected text becomes the caption: one line, its brackets marked when they do not pair up.
    static func caption(_ text: String) -> String {
        let line = text.split(whereSeparator: \.isWhitespace).joined(separator: " ")
        var depth = 0, pairs = true
        for c in line.replacingOccurrences(of: #"\\."#, with: "", options: .regularExpression) {
            if c == "[" { depth += 1 } else if c == "]" { depth -= 1; if depth < 0 { pairs = false } }
        }
        return pairs && depth == 0 ? line : line.replacingOccurrences(of: #"\\?([\[\]])"#, with: #"\\$1"#, options: .regularExpression)
    }

    static func picture(_ link: String, _ chosen: String) -> Insert.Command {
        let plain = link.range(of: #"[\s()<>]"#, options: .regularExpression) == nil
        let target = plain ? link : "<" + link.replacingOccurrences(of: "<", with: "\\<").replacingOccurrences(of: ">", with: "\\>") + ">"
        return Insert.Command(text: "![\(caption(chosen))¦](\(target))")
    }

    /// Said before a table's file from elsewhere is copied; the same words as in `attach.js`.
    static func copyWarning(_ name: String, _ copy: String) -> String {
        "A copy, \(copy), is linked and read again at every build. Later changes to the original will not reach the document: change the copy, or move \(name) into the project first."
    }

    /// Said after it, beside the button that links the original after all. Only here: a page never learns where a chosen file lies.
    static let originalWarning = " The original can be linked too, but then the document builds only on this computer, and no longer once either file is moved."

    /// The way from one folder to a file, both by their real places: `../elsewhere/m.csv`.
    static func way(from folder: URL, to file: URL) -> String {
        let a = real(folder).split(separator: "/"), b = real(file).split(separator: "/"), same = zip(a, b).prefix { $0 == $1 }.count
        return ([String](repeating: "..", count: a.count - same) + b.dropFirst(same).map(String.init)).joined(separator: "/")
    }
    /// Foundation's own `resolvingSymlinksInPath` leaves `/private` out, and the way would be a step short.
    static func real(_ url: URL) -> String {
        guard let c = realpath(url.path, nil) else { return url.path }
        defer { free(c) }
        return String(cString: c)
    }

    static func linked(_ link: String) -> Insert.Command {
        Insert.Command(text: "::: {.csv file=\"\(link.replacingOccurrences(of: "\\", with: "\\\\").replacingOccurrences(of: "\"", with: "\\\""))\"}\n:::¦", block: true)
    }

    private static func line(_ cells: [String]) -> String { "| " + cells.joined(separator: " | ") + " |" }
    private static func rule(_ columns: Int) -> String { "|" + String(repeating: "---|", count: columns) }

    /// `rows` with the head.
    static func empty(columns: Int, rows: Int) -> Insert.Command {
        let blank = [String](repeating: " ", count: columns)
        return Insert.Command(text: ([line(["¦ "] + blank.dropFirst()), rule(columns)] + [String](repeating: line(blank), count: rows - 1)).joined(separator: "\n"), block: true)
    }

    static func filled(_ rows: [[String]]) -> Insert.Command {
        let columns = rows.map(\.count).max() ?? 1
        func cell(_ row: [String], _ i: Int) -> String {
            let text = i < row.count ? row[i].trimmingCharacters(in: .whitespacesAndNewlines).replacingOccurrences(of: #"\s*[\r\n]+\s*"#, with: " ", options: .regularExpression) : ""
            return text.isEmpty ? " " : text.replacingOccurrences(of: "|", with: "\\|")
        }
        var lines = rows.map { row in line((0..<columns).map { cell(row, $0) }) }
        lines.insert(rule(columns), at: 1)
        return Insert.Command(text: lines.joined(separator: "\n") + "¦", block: true)
    }

    /// The rows of a CSV; what separates its cells is the one of `, ; tab |` that the first line has most of.
    static func rows(_ csv: String) -> [[String]] {
        let text = Array(csv.replacingOccurrences(of: "\r\n", with: "\n").replacingOccurrences(of: "\r", with: "\n").unicodeScalars), first = text.prefix { $0 != "\n" }
        var mark: Unicode.Scalar = ",", most = 0
        for m in [",", ";", "\t", "|"] as [Unicode.Scalar] { let n = first.filter { $0 == m }.count; if n > most { (mark, most) = (m, n) } }
        var rows: [[String]] = [], row: [String] = [], cell = String.UnicodeScalarView(), quoted = false, i = 0
        func endCell() { row.append(String(cell)); cell = String.UnicodeScalarView() }
        func endRow() { endCell(); if row != [""] { rows.append(row) }; row = [] }
        while i < text.count {
            let c = text[i]
            if quoted {
                if c != "\"" { cell.append(c) } else if i + 1 < text.count, text[i + 1] == "\"" { cell.append(c); i += 1 } else { quoted = false }
            } else if c == "\"" { quoted = true } else if c == mark { endCell() } else if c == "\n" { endRow() } else { cell.append(c) }
            i += 1
        }
        endRow()
        return rows
    }
}

/// The two commands in an editor window.
final class Attacher {
    private weak var owner: EditorWindowController?
    private var waiting: NSObjectProtocol?
    /// The checks answer the panels themselves: the file that is chosen (nil: cancelled) and the button of a question.
    var chosen: (() -> URL?)?, answer: ((String) -> Int)?

    init(_ owner: EditorWindowController) { self.owner = owner }

    func image() {
        guard let file = saved("A picture is linked beside its document, or copied there.") else { return }
        choose(Attach.images, beside: file) { [weak self] picked in
            self?.attach(picked, kind: "image", to: file, folder: "pictureFolder", pattern: "pictureName") { link in
                guard let tv = self?.owner?.parts.textView else { return }
                self?.put(Attach.picture(link, (tv.string as NSString).substring(with: tv.selectedRange())), instead: true)
            }
        }
    }

    func table() {
        guard let window = owner?.window else { return }
        let sheet = TableSheet(columns: max(1, Settings.int("tableGridColumns")), rows: max(2, Settings.int("tableGridRows")))
        self.sheet = sheet
        window.beginSheet(sheet) { [weak self] _ in
            guard let self else { return }
            self.sheet = nil
            switch sheet.said {
            case .insert: self.empty(columns: sheet.grid.columns, rows: sheet.grid.rows)
            case .file: self.fromFile()
            case .cancel: break
            }
        }
    }
    private(set) var sheet: TableSheet?

    /// There is no largest table, but a very large one may be a slip of the finger: asked about (`tableAskCells`).
    private func empty(columns: Int, rows: Int) {
        let most = Settings.int("tableAskCells"), (cells, over) = columns.multipliedReportingOverflow(by: rows)
        guard most > 0, over || cells > most else { put(Attach.empty(columns: columns, rows: rows)); return }
        DispatchQueue.main.async { [weak self] in        // once the sheet is gone
            self?.ask("A table of \(over ? "too many" : cells.formatted()) cells?", "\(columns) columns and \(rows) rows make the text very long.", over ? ["Cancel"] : ["Put It In", "Cancel"]) {
                if $0 == 0, !over { self?.put(Attach.empty(columns: columns, rows: rows)) }
            }
        }
    }

    private func fromFile() {
        guard let file = saved("A table's file is linked beside its document, or copied there.") else { return }
        choose(Attach.tables, beside: file, says: "CSV, TSV, Excel or OpenDocument (.ods)") { [weak self] picked in
            guard let self else { return }
            // an Excel file, or one in an older encoding, is read by pdfmd alone
            var rows: [[String]]?, size = ""
            if ["csv", "tsv"].contains(picked.pathExtension.lowercased()), let text = try? String(contentsOf: picked, encoding: .utf8) {
                let all = Attach.rows(text.hasPrefix("\u{FEFF}") ? String(text.dropFirst()) : text)
                guard let columns = all.map(\.count).max() else { self.say("\(picked.lastPathComponent) is empty.", ""); return }
                (rows, size) = (all, "\(all.count) \(all.count == 1 ? "row" : "rows"), \(columns) \(columns == 1 ? "column" : "columns"). ")
            }
            let link = { self.attach(picked, kind: "table", to: file, folder: "tableFolder", pattern: "tableName") { self.put(Attach.linked($0)) } }
            let offer = { (title: String, text: String, button: String, original: (() -> Void)?) in
                var ways: [(String, () -> Void)] = [(button, link)]
                if let rows { ways.append(("Put It In as Text", { self.put(Attach.filled(rows)) })) }
                if let original { ways.append(("Link the Original (Not Recommended)", original)) }
                self.ask(title, size + text + (rows == nil ? "" : " As text the table stands in the document.") + (original == nil ? "" : Attach.originalWarning), ways.map(\.0) + ["Cancel"]) {
                    if ways.indices.contains($0) { ways[$0].1() }
                }
            }
            // first only a look: a file from elsewhere is copied, and what is changed in it later never reaches the document
            self.send(picked, kind: "table", to: file, folder: "tableFolder", pattern: "tableName", look: true) { answer in
                if answer["copied"] as? Bool == true, let copy = answer["path"] as? String {
                    offer("\(picked.lastPathComponent) is not in this project", Attach.copyWarning(picked.lastPathComponent, copy), "Copy and Link", (answer["home"] as? String).map { home in
                        { self.original(picked, to: file, home: StudioServer.projectFolder(of: file).appendingPathComponent(home)) }
                    })
                } else if rows != nil { offer(picked.lastPathComponent, "A linked file is read again at every build.", "Link the File", nil) } else { link() }
            }
        }
    }

    /// The original itself: pdfmd refuses a file outside the document's folder unless this person allowed it for this document, which is what this does. Only then the text names it.
    private func original(_ picked: URL, to file: URL, home: URL) {
        DispatchQueue.global(qos: .userInitiated).async { [weak self] in
            let answer = PdfmdTool.tell("--trust-file", [Attach.real(picked), Attach.real(file)])
            DispatchQueue.main.async {
                guard let self else { return }
                if answer.done { self.put(Attach.linked(Attach.way(from: home, to: picked))) }
                else { self.say("\(picked.lastPathComponent) was not linked.", answer.said.split(whereSeparator: \.isNewline).last.map(String.init) ?? "pdfmd gave no reason. It has to be 3.35.220 or newer.") }
            }
        }
    }

    // MARK: the panels

    /// The document's file; without one there is nothing to link from.
    private func saved(_ why: String) -> URL? {
        if let file = owner?.document?.fileURL { return file }
        ask("Save this document first", why, ["Save…", "Cancel"]) { [weak self] in if $0 == 0 { (self?.owner?.document as? NSDocument)?.save(nil) } }
        return nil
    }

    private func choose(_ types: [UTType], beside file: URL, says: String = "", then: @escaping (URL) -> Void) {
        if let chosen { if let url = chosen() { then(url) }; return }
        guard let window = owner?.window else { return }
        let panel = NSOpenPanel()
        panel.allowedContentTypes = types
        panel.message = says
        panel.directoryURL = file.deletingLastPathComponent()
        panel.beginSheetModal(for: window) { if $0 == .OK, let url = panel.url { DispatchQueue.main.async { then(url) } } }       // once the sheet is gone: the next question is one too
    }

    private func ask(_ title: String, _ text: String, _ buttons: [String], then: @escaping (Int) -> Void) {
        if let answer { then(answer(title)); return }
        guard let window = owner?.window else { return }
        let alert = NSAlert()
        alert.messageText = title; alert.informativeText = text
        for b in buttons { alert.addButton(withTitle: b) }
        alert.beginSheetModal(for: window) { reply in DispatchQueue.main.async { then(reply.rawValue - NSApplication.ModalResponse.alertFirstButtonReturn.rawValue) } }
    }
    private func say(_ title: String, _ text: String) { ask(title, text, ["OK"]) { _ in } }

    // MARK: the server and the text

    private func attach(_ picked: URL, kind: String, to file: URL, folder: String, pattern: String, then: @escaping (String) -> Void) {
        send(picked, kind: kind, to: file, folder: folder, pattern: pattern) { if let link = $0["link"] as? String { then(link) } }
    }

    /// `look`: only what would be done.
    private func send(_ picked: URL, kind: String, to file: URL, folder: String, pattern: String, look: Bool = false, then: @escaping ([String: Any]) -> Void) {
        let home = StudioServer.projectFolder(of: file), top = FolderServer.key(home) + "/"
        func inside(_ url: URL) -> String? { let path = FolderServer.key(url); return path.hasPrefix(top) ? String(path.dropFirst(top.count)) : nil }
        guard let document = inside(file) else { return }
        var body: [String: Any] = ["document": document, "kind": kind, "folder": Settings.string(folder), "pattern": Settings.string(pattern), "look": look]
        if let own = inside(picked) { body["path"] = own } else {
            do { body["data"] = try Data(contentsOf: picked).base64EncodedString() } catch { say("\(picked.lastPathComponent) cannot be read.", error.localizedDescription); return }
            body["name"] = picked.lastPathComponent
        }
        let server = FolderServer.of(home)
        server.join(self)                                   // it runs already when the sidebar or the live view is open, else it is started for this
        whenReady(server) { [weak self] why in
            guard let self else { return }
            let end = { (answer: [String: Any]?, why: String?) in
                server.leave(self)
                if let answer, answer["link"] != nil { then(answer) } else { self.say("\(picked.lastPathComponent) was not put in.", why ?? "pdfmd's server gave no answer.") }
            }
            if let why { end(nil, why); return }
            server.ask("/api/attach", body: body) { answer, why in end(answer, why) }
        }
    }

    private func whenReady(_ server: FolderServer, then: @escaping (String?) -> Void) {
        func done() -> Bool {
            switch server.state {
            case .ready: then(nil); return true
            case .failed(let why): then(why); return true
            case .idle, .starting: return false
            }
        }
        if let waiting { NotificationCenter.default.removeObserver(waiting) }
        waiting = nil
        if done() { return }
        waiting = NotificationCenter.default.addObserver(forName: FolderServer.changed, object: server, queue: .main) { [weak self] _ in
            guard let self, let token = self.waiting, server.state != .starting else { return }
            NotificationCenter.default.removeObserver(token); self.waiting = nil
            _ = done()
        }
    }

    /// Puts one of `Attach`'s texts at the caret; `instead` of the selected text, else after it. One step for Undo.
    private func put(_ command: Insert.Command, instead: Bool = false) {
        guard let owner, let text = owner.parts.textView.textStorage?.mutableString, owner.parts.textView.isEditable else { return }
        let tv = owner.parts.textView, selection = tv.selectedRange()
        var e = Insert.edit(command, in: text, selection: instead ? NSRange(location: selection.location, length: 0) : selection, last: nil, lineEnd: tv.lineBreak(), indent: .chosen)
        if instead { e = Insert.Edit(range: selection, put: e.put, selection: e.selection, last: nil) }
        tv.make(e)
        owner.window?.makeFirstResponder(tv)
    }
}

/// How large a table is to be, as in Word: a field of boxes, by the pointer or the arrow keys, and two numbers for any size.
final class TableSheet: NSPanel, NSTextFieldDelegate {
    enum Said { case insert, file, cancel }
    private(set) var said = Said.cancel
    let grid: TableGrid
    let wide = NSTextField(), high = NSTextField()

    init(columns: Int, rows: Int) {
        grid = TableGrid(columns: columns, rows: rows)
        super.init(contentRect: .zero, styleMask: [.titled], backing: .buffered, defer: true)
        let title = NSTextField(labelWithString: "Table")
        title.font = .boldSystemFont(ofSize: NSFont.systemFontSize)
        for (field, name) in [(wide, "Columns"), (high, "Rows")] {
            field.delegate = self; field.alignment = .right; field.setAccessibilityLabel(name)
            field.widthAnchor.constraint(equalToConstant: 64).isActive = true
        }
        let head = NSTextField(labelWithString: "with the head")
        head.textColor = .secondaryLabelColor
        let size = NSStackView(views: [NSTextField(labelWithString: "Columns"), wide, NSTextField(labelWithString: "Rows"), high, head])
        size.setCustomSpacing(16, after: wide)
        let file = NSButton(title: "From a File…", target: self, action: #selector(takeFile)), cancel = NSButton(title: "Cancel", target: self, action: #selector(stop)), insert = NSButton(title: "Insert", target: self, action: #selector(put))
        file.toolTip = "CSV, TSV, Excel or OpenDocument (.ods)"
        cancel.keyEquivalent = "\u{1b}"; insert.keyEquivalent = "\r"
        let buttons = NSStackView(); buttons.addView(file, in: .leading); buttons.addView(cancel, in: .trailing); buttons.addView(insert, in: .trailing)
        let all = NSStackView(views: [title, grid, size, buttons])
        all.orientation = .vertical; all.alignment = .leading; all.spacing = 10
        all.edgeInsets = NSEdgeInsets(top: 16, left: 20, bottom: 16, right: 20)
        buttons.widthAnchor.constraint(equalTo: all.widthAnchor, constant: -40).isActive = true
        grid.widthAnchor.constraint(equalTo: buttons.widthAnchor).isActive = true
        contentView = all
        setContentSize(all.fittingSize)
        initialFirstResponder = grid
        grid.changed = { [weak self] in self?.tell() }
        grid.pressed = { [weak self] in self?.put() }
        tell()
    }
    private func tell(but typed: NSTextField? = nil) {
        if typed !== wide { wide.stringValue = String(grid.columns) }
        if typed !== high { high.stringValue = String(grid.rows) }
    }
    func controlTextDidChange(_ note: Notification) {
        let typed = note.object as? NSTextField, changed = grid.changed
        grid.changed = {}                       // the field that is typed in keeps what stands there, also when it is empty for a moment
        grid.take(columns: Int(wide.stringValue.filter(\.isNumber)) ?? 1, rows: Int(high.stringValue.filter(\.isNumber)) ?? 2)
        grid.changed = changed
        tell(but: typed)
    }
    func controlTextDidEndEditing(_ note: Notification) { tell() }
    private func end(_ what: Said) { said = what; sheetParent?.endSheet(self) }
    @objc func put() { end(.insert) }
    @objc func takeFile() { end(.file) }
    @objc func stop() { end(.cancel) }
}

/// The boxes are where it starts, no limit: the arrow keys and a drag go on past the edge.
final class TableGrid: NSView {
    let most: (columns: Int, rows: Int)
    private(set) var columns: Int, rows: Int            // rows with the head
    var changed: () -> Void = {}, pressed: () -> Void = {}
    private static let box = NSSize(width: 32, height: 20), gap: CGFloat = 3

    init(columns: Int, rows: Int) {
        most = (columns, rows)
        (self.columns, self.rows) = (min(3, columns), min(3, rows))
        super.init(frame: .zero)
        setContentHuggingPriority(.defaultLow, for: .horizontal)
        setAccessibilityElement(true); setAccessibilityRole(.group); setAccessibilityLabel("Columns and rows, by the arrow keys"); setAccessibilityValue(words)
    }
    required init?(coder: NSCoder) { nil }

    var words: String { "\(columns) \(columns == 1 ? "column" : "columns"), \(rows) rows with the head" }
    override var isFlipped: Bool { true }
    override var acceptsFirstResponder: Bool { true }
    override var intrinsicContentSize: NSSize { NSSize(width: CGFloat(most.columns) * (Self.box.width + Self.gap), height: CGFloat(most.rows) * (Self.box.height + Self.gap)) }
    override var focusRingMaskBounds: NSRect { bounds }
    override func drawFocusRingMask() { bounds.fill() }

    /// To a size: one column, a head and one row at least.
    func take(columns c: Int, rows r: Int) {
        (columns, rows) = (max(1, c), max(2, r))
        needsDisplay = true
        setAccessibilityValue(words); changed()
    }

    override func draw(_ dirty: NSRect) {
        let w = bounds.width / CGFloat(most.columns), h = bounds.height / CGFloat(most.rows)
        for r in 0..<most.rows {
            for c in 0..<most.columns {
                let path = NSBezierPath(roundedRect: NSRect(x: CGFloat(c) * w, y: CGFloat(r) * h, width: w - Self.gap, height: h - Self.gap).insetBy(dx: 0.5, dy: 0.5), xRadius: 3, yRadius: 3), on = c < columns && r < rows
                (on ? NSColor.controlAccentColor.withAlphaComponent(0.75) : NSColor.controlBackgroundColor).setFill(); path.fill()
                (on ? NSColor.controlAccentColor : NSColor.separatorColor).setStroke(); path.stroke()
            }
        }
    }

    override func updateTrackingAreas() {
        super.updateTrackingAreas()
        for a in trackingAreas { removeTrackingArea(a) }
        addTrackingArea(NSTrackingArea(rect: .zero, options: [.mouseMoved, .activeInKeyWindow, .inVisibleRect], owner: self))
    }
    private func follow(_ event: NSEvent) {
        let p = convert(event.locationInWindow, from: nil)
        take(columns: Int(p.x / (bounds.width / CGFloat(most.columns))) + 1, rows: Int(p.y / (bounds.height / CGFloat(most.rows))) + 1)
    }
    override func mouseMoved(with event: NSEvent) { follow(event) }
    override func mouseDragged(with event: NSEvent) { follow(event) }
    override func mouseDown(with event: NSEvent) { follow(event) }
    override func mouseUp(with event: NSEvent) { if bounds.contains(convert(event.locationInWindow, from: nil)) { pressed() } }
    override func keyDown(with event: NSEvent) {
        switch event.specialKey {
        case .rightArrow?: take(columns: columns + 1, rows: rows)
        case .leftArrow?: take(columns: columns - 1, rows: rows)
        case .downArrow?: take(columns: columns, rows: rows + 1)
        case .upArrow?: take(columns: columns, rows: rows - 1)
        default: super.keyDown(with: event)
        }
    }
}
