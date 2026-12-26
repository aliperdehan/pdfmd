import Cocoa
import UniformTypeIdentifiers

/// The sidebar of an editor window: the files of the document's folder, as pdfmd lists them, and under them the outline of the text, each in its own
/// part with a divider between. A click on a file goes to its tab or opens one; a click on a heading goes there; the file and the heading that the caret is
/// in are marked. Nothing is started or read before the sidebar is shown for the first time.
final class SidebarController: NSViewController, NSOutlineViewDataSource, NSOutlineViewDelegate, NSTableViewDataSource, NSTableViewDelegate, NSSplitViewDelegate {
    /// A folder or a file of the list.
    final class Node: NSObject {
        let name: String, path: String, kind: String
        var children: [Node]?       // nil = a file
        init(name: String, path: String, kind: String, children: [Node]? = nil) { self.name = name; self.path = path; self.kind = kind; self.children = children }
    }

    /// A list that answers Return like a click.
    private final class FileList: NSOutlineView {
        override func keyDown(with event: NSEvent) { if event.keyCode == 36 || event.keyCode == 76 { sendAction(action, to: target) } else { super.keyDown(with: event) } }
    }
    private final class HeadingList: NSTableView {
        override func keyDown(with event: NSEvent) { if event.keyCode == 36 || event.keyCode == 76 { sendAction(action, to: target) } else { super.keyDown(with: event) } }
    }

    weak var owner: EditorWindowController?
    private let panes = NSSplitView()
    let files: NSOutlineView = FileList(), outline: NSTableView = HeadingList()
    /// What stands in place of the files or under them: why there are none, or that not all are listed.
    let note = NSTextField(wrappingLabelWithString: "")
    /// Said under "Outline" once the text was read and has none; not before.
    let bare = NSTextField(labelWithString: "No headings")
    let again = NSButton(title: "Try Again", target: nil, action: nil)
    private(set) var roots: [Node] = []
    private(set) var headings: [Outline.Heading] = []
    private(set) var isActive = false
    private(set) var server: FolderServer?
    private var arranging = false           // the list is being put in order by the app, not by the person
    private var divided: CGFloat = 0        // the height of the sidebar that the line between the two parts was last put for
    private var observers: [NSObjectProtocol] = []
    private var pending: DispatchWorkItem?
    /// For the self-test: how often the outline was worked out.
    private(set) var readings = 0
    private var asked = 0       // a reading that was overtaken by a later one is dropped

    override func loadView() { view = NSView(frame: NSRect(x: 0, y: 0, width: CGFloat(Settings.number("sidebarWidth")), height: 400)) }

    // MARK: the views

    private func build() {
        guard panes.superview == nil else { return }
        for list in [files, outline] {
            let column = NSTableColumn(identifier: .init("name"))
            column.resizingMask = .autoresizingMask
            list.addTableColumn(column)
            list.headerView = nil
            list.style = .sourceList
            list.rowSizeStyle = .default
            list.allowsMultipleSelection = false
            list.allowsEmptySelection = true
            list.target = self
        }
        files.outlineTableColumn = files.tableColumns[0]
        files.action = #selector(fileClicked(_:))
        outline.action = #selector(headingClicked(_:))
        files.dataSource = self; files.delegate = self
        outline.dataSource = self; outline.delegate = self
        files.setAccessibilityLabel("Files"); outline.setAccessibilityLabel("Outline")
        note.font = .systemFont(ofSize: NSFont.smallSystemFontSize)
        note.textColor = .secondaryLabelColor
        note.isSelectable = true
        bare.font = note.font; bare.textColor = note.textColor; bare.isHidden = true
        again.controlSize = .small
        again.bezelStyle = .rounded
        again.target = self
        again.action = #selector(tryAgain(_:))
        panes.isVertical = false
        panes.dividerStyle = .thin
        panes.delegate = self
        panes.addArrangedSubview(part("Files", files, below: [note, again]))
        panes.addArrangedSubview(part("Outline", outline, above: [bare]))
        // held at the edges: a frame set here is that of a sidebar still sliding open, and an autoresizing mask keeps the difference for good
        panes.translatesAutoresizingMaskIntoConstraints = false
        view.addSubview(panes)
        NSLayoutConstraint.activate([panes.leadingAnchor.constraint(equalTo: view.leadingAnchor), panes.trailingAnchor.constraint(equalTo: view.trailingAnchor),
                                     panes.topAnchor.constraint(equalTo: view.topAnchor), panes.bottomAnchor.constraint(equalTo: view.bottomAnchor)])
    }

    private func part(_ title: String, _ list: NSTableView, above: [NSView] = [], below: [NSView] = []) -> NSView {
        let label = NSTextField(labelWithString: title)
        label.font = .systemFont(ofSize: NSFont.smallSystemFontSize, weight: .semibold)
        label.textColor = .secondaryLabelColor
        let scroll = NSScrollView()
        scroll.documentView = list
        scroll.drawsBackground = false
        scroll.hasVerticalScroller = true
        scroll.autohidesScrollers = true
        let stack = NSStackView(views: [label] + above + [scroll] + below)
        stack.orientation = .vertical
        stack.alignment = .leading
        stack.spacing = 4
        stack.edgeInsets = NSEdgeInsets(top: 8, left: 0, bottom: 6, right: 0)
        scroll.setContentHuggingPriority(.init(1), for: .vertical)
        scroll.setContentCompressionResistancePriority(.init(1), for: .vertical)
        scroll.widthAnchor.constraint(equalTo: stack.widthAnchor).isActive = true
        for v in [label] + above + below {
            v.setContentCompressionResistancePriority(.init(1), for: .horizontal)
            stack.setCustomSpacing(4, after: v)
        }
        for v in [label] + above + below { v.leadingAnchor.constraint(equalTo: stack.leadingAnchor, constant: 16).isActive = true }
        for v in below { v.trailingAnchor.constraint(lessThanOrEqualTo: stack.trailingAnchor, constant: -10).isActive = true }
        return stack
    }

    override func viewDidLayout() {
        super.viewDidLayout()
        guard isActive, panes.bounds.height > 50, panes.bounds.height != divided else { return }
        divided = panes.bounds.height
        panes.layoutSubtreeIfNeeded()           // before its parts have a place, the line cannot be moved
        panes.setPosition(panes.bounds.height * CGFloat(min(90, max(10, Settings.number("sidebarFilesPercent")))) / 100, ofDividerAt: 0)
    }

    func splitViewDidResizeSubviews(_ notification: Notification) {
        guard NSSplitView.isDragged, divided > 0, panes.bounds.height > 0 else { return }
        Settings.store.set(Double(Int(100 * panes.arrangedSubviews[0].frame.height / panes.bounds.height)), forKey: "sidebarFilesPercent")
    }

    // MARK: shown and hidden

    /// The sidebar is on the screen: it follows the document's folder and the text.
    func start() {
        guard !isActive, let owner else { return }
        isActive = true
        build()
        let center = NotificationCenter.default
        observers = [
            center.addObserver(forName: NSText.didChangeNotification, object: owner.parts.textView, queue: .main) { [weak self] _ in self?.textEdited() },
            center.addObserver(forName: NSTextView.didChangeSelectionNotification, object: owner.parts.textView, queue: .main) { [weak self] _ in self?.markHeading() },
            center.addObserver(forName: NSWindow.didBecomeKeyNotification, object: owner.window, queue: .main) { [weak self] _ in self?.server?.refresh() },
            center.addObserver(forName: Settings.changed, object: nil, queue: .main) { [weak self] _ in self?.repaintFiles() },
            center.addObserver(forName: FolderServer.changed, object: nil, queue: .main) { [weak self] n in if let self, n.object as? FolderServer === self.server { self.showFiles() } },
        ]
        documentChanged()
    }

    /// The sidebar is hidden or the window closed: the server ends with its last window.
    func stop() {
        guard isActive else { return }
        isActive = false
        pending?.cancel(); pending = nil
        for o in observers { NotificationCenter.default.removeObserver(o) }
        observers = []
        server?.leave(self)
        server = nil
    }

    private var file: URL? { (owner?.document as? NSDocument)?.fileURL }

    /// Another name, folder or text (a new document that was saved, Save As, a reload).
    func documentChanged() {
        guard isActive else { return }
        let folder = file.map(StudioServer.projectFolder)
        if folder.map(FolderServer.key) != server.map({ FolderServer.key($0.folder) }) {
            server?.leave(self)
            server = folder.map(FolderServer.of)
            server?.join(self)
        }
        showFiles()
        readOutline()
    }

    @objc private func tryAgain(_ sender: Any?) { server?.refresh() }

    // MARK: files

    /// The list as folders and files: folders first, both in the Finder's order.
    static func tree(_ files: [FolderServer.File]) -> [Node] {
        let top = Node(name: "", path: "", kind: "folder", children: [])
        var folders = ["": top]
        func folder(_ path: String) -> Node {
            if let known = folders[path] { return known }
            let cut = path.lastIndex(of: "/")
            let above = folder(cut.map { String(path[..<$0]) } ?? ""), new = Node(name: cut.map { String(path[path.index(after: $0)...]) } ?? path, path: path, kind: "folder", children: [])
            above.children!.append(new)
            folders[path] = new
            return new
        }
        for f in files {
            let cut = f.name.lastIndex(of: "/")
            folder(cut.map { String(f.name[..<$0]) } ?? "").children!.append(Node(name: cut.map { String(f.name[f.name.index(after: $0)...]) } ?? f.name, path: f.name, kind: f.kind))
        }
        func order(_ n: Node) {
            n.children?.sort { a, b in (a.children != nil) != (b.children != nil) ? a.children != nil : a.name.localizedStandardCompare(b.name) == .orderedAscending }
            n.children?.forEach(order)
        }
        order(top)
        return top.children!
    }

    /// The document's own place in the list ("parts/01.md").
    private var here: String? {
        guard let server, let file else { return nil }
        let folder = FolderServer.key(server.folder), path = FolderServer.key(file)
        return path.hasPrefix(folder + "/") ? String(path.dropFirst(folder.count + 1)) : nil
    }

    /// The folder that is listed.
    var folderKey: String? { server.map { FolderServer.key($0.folder) } }

    /// How far the list of files is scrolled.
    var filesTop: CGFloat {
        get { files.enclosingScrollView?.contentView.bounds.minY ?? 0 }
        set {
            guard let scroll = files.enclosingScrollView else { return }
            scroll.contentView.scroll(to: scroll.contentView.constrainBoundsRect(NSRect(origin: NSPoint(x: 0, y: newValue), size: scroll.contentView.bounds.size)).origin)
            scroll.reflectScrolledClipView(scroll.contentView)
        }
    }

    func showFiles() {
        guard isActive else { return }
        var said = "", retry = false
        switch server?.state {
        case nil: said = "Save the document to see the files beside it."
        case .idle, .starting: said = server!.project.files.isEmpty ? "Looking for the files…" : ""
        case .failed(let why): said = "The files need pdfmd. " + why; retry = true
        case .ready: if let limit = server!.project.limit { said = "This folder is large: only the first \(limit) files and folders are listed (serve-max-files in pdfmd's setup)." }
        }
        note.stringValue = said
        note.isHidden = said.isEmpty
        again.isHidden = !retry
        arranging = true
        roots = SidebarController.tree(server?.project.files ?? [])
        files.reloadData()
        let parts = (here ?? "").split(separator: "/").dropLast().map(String.init)
        let above = Set(parts.indices.map { parts[0...$0].joined(separator: "/") })
        func open(_ nodes: [Node]) {
            for n in nodes where n.children != nil && (server?.opened[n.path] ?? above.contains(n.path)) { files.expandItem(n); open(n.children!) }
        }
        open(roots)
        markFile()
        arranging = false
    }

    private func markFile() {
        let row = here.flatMap { path in (0..<files.numberOfRows).first { (files.item(atRow: $0) as? Node)?.path == path } }
        files.selectRowIndexes(row.map { [$0] } ?? [], byExtendingSelection: false)
        if let row { files.scrollRowToVisible(row) }
    }

    func outlineView(_ view: NSOutlineView, numberOfChildrenOfItem item: Any?) -> Int { ((item as? Node)?.children ?? (item == nil ? roots : [])).count }
    func outlineView(_ view: NSOutlineView, child index: Int, ofItem item: Any?) -> Any { ((item as? Node)?.children ?? roots)[index] }
    func outlineView(_ view: NSOutlineView, isItemExpandable item: Any) -> Bool { (item as? Node)?.children != nil }
    func outlineViewItemDidExpand(_ n: Notification) { if !arranging, let node = n.userInfo?["NSObject"] as? Node { server?.opened[node.path] = true } }
    func outlineViewItemDidCollapse(_ n: Notification) { if !arranging, let node = n.userInfo?["NSObject"] as? Node { server?.opened[node.path] = false } }

    static let symbols = ["folder": "folder", "markdown": "doc.text", "pdf": "doc.richtext", "image": "photo", "bib": "books.vertical", "csv": "tablecells"]

    func outlineView(_ view: NSOutlineView, viewFor column: NSTableColumn?, item: Any) -> NSView? {
        guard let node = item as? Node else { return nil }
        let cell = SidebarCell.reuse(in: view, id: "file")
        let mark = node.children == nil ? FileIcons.mark(for: node.path) : nil
        cell.show(node.name, symbol: Self.symbols[node.kind] ?? "doc", mark: mark?.image, tint: mark?.colour, more: node.path == server?.project.main ? "main" : "", indent: 0)
        cell.toolTip = node.path
        return cell
    }

    /// The rows anew, as they stand: another look or colour of their icons.
    private func repaintFiles() { files.reloadData(forRowIndexes: IndexSet(0..<files.numberOfRows), columnIndexes: [0]) }

    @objc private func fileClicked(_ sender: Any?) {
        let row = files.clickedRow >= 0 ? files.clickedRow : files.selectedRow
        guard let node = files.item(atRow: row) as? Node else { markFile(); return }
        if node.children != nil {
            if files.isItemExpanded(node) { files.animator().collapseItem(node) } else { files.animator().expandItem(node) }
            markFile()
            return
        }
        open(node.path)
        markFile()          // this window's file stays marked in it, whatever was opened
        if !Settings.checking, let owner { owner.window?.makeFirstResponder(owner.parts.textView) }     // back in this window, the keys go to the text
    }

    enum Way { case here, otherApp, finder }

    /// Where a file of the list opens: text, PDF and web pages here; pictures, films and office documents in their own app. Anything else is only shown in the
    /// Finder: a click must not start a program that came with somebody's folder.
    static func way(for url: URL) -> Way {
        if isPDFFile(url) || isHTMLFile(url) { return .here }
        let type = UTType(filenameExtension: url.pathExtension)
        if let type, [.image, .audiovisualContent].contains(where: { type.conforms(to: $0) }), !type.conforms(to: .svg) { return .otherApp }
        guard let handle = try? FileHandle(forReadingFrom: url) else { return .finder }
        defer { try? handle.close() }
        let start = (try? handle.read(upToCount: 8000)) ?? Data()               // as Git tells text from the rest: a zero byte near the start
        if !start.contains(0) { return .here }
        let documents = ["docx", "doc", "odt", "rtfd", "pptx", "ppt", "odp", "key", "xlsx", "xls", "ods", "pages", "numbers", "epub"]
        return documents.contains(url.pathExtension.lowercased()) ? .otherApp : .finder
    }

    /// Goes to the file's tab or window, or opens it as a tab beside this one.
    func open(_ path: String) {
        guard let server, let owner else { return }
        let url = server.folder.appendingPathComponent(path)
        if path == here { if !Settings.checking { owner.window?.makeFirstResponder(owner.parts.textView) }; return }
        Self.open(url, beside: owner)
    }

    static func open(_ url: URL, beside owner: EditorWindowController) {
        switch way(for: url) {
        case .otherApp: if !Settings.checking { NSWorkspace.shared.open(url) }
        case .finder: if !Settings.checking { NSWorkspace.shared.activateFileViewerSelecting([url]) }
        case .here:
            NSDocumentController.shared.openDocument(withContentsOf: url, display: false) { [weak owner] doc, already, error in
                if let error { if !Settings.checking { NSApp.presentError(error) }; return }
                guard let doc else { return }
                if doc.windowControllers.isEmpty { doc.makeWindowControllers() }
                guard let window = doc.windowControllers.first?.window else { return }
                if !already, let host = owner?.window { TabPanes.add(window, beside: host) }
                if !Settings.checking { doc.showWindows() }
            }
        }
    }

    // MARK: the outline

    /// Only Markdown has headings; a `#` in a script or a YAML file is a comment. The names are those of `KINDS` in lib/pdfmd_serve/core.py and Quarto's; a new document counts.
    static func hasOutline(_ file: URL?) -> Bool { file.map { ["md", "markdown", "qmd", "rmd"].contains($0.pathExtension.lowercased()) } ?? true }

    private func textEdited() {
        pending?.cancel()
        let work = DispatchWorkItem { [weak self] in self?.readOutline() }
        pending = work
        DispatchQueue.main.asyncAfter(deadline: .now() + .milliseconds(max(0, Settings.int("outlineDelayMs"))), execute: work)
    }

    private func readOutline() {
        pending?.cancel(); pending = nil
        guard isActive, let owner else { return }
        asked += 1
        guard Self.hasOutline(file) else { show([]); return }
        let text = owner.currentString(), number = asked
        DispatchQueue.global(qos: .userInitiated).async { [weak self] in
            let found = Outline.headings(text)
            DispatchQueue.main.async { if let self, self.isActive, self.asked == number { self.readings += 1; self.show(found) } }
        }
    }

    private func show(_ found: [Outline.Heading]) {
        let same = found.map(\.title) == headings.map(\.title) && found.map(\.level) == headings.map(\.level)
        headings = found
        bare.isHidden = !found.isEmpty
        if !same || outline.numberOfRows != found.count { outline.reloadData() }
        markHeading()
    }

    /// The heading the caret is under is the marked one.
    private func markHeading() {
        guard isActive, let tv = owner?.parts.textView else { return }
        let row = Outline.current(headings, at: tv.selectedRange().location)
        guard row != (outline.selectedRow < 0 ? nil : outline.selectedRow), row ?? 0 < outline.numberOfRows else { return }
        outline.selectRowIndexes(row.map { [$0] } ?? [], byExtendingSelection: false)
        if let row { outline.scrollRowToVisible(row) }
    }

    func numberOfRows(in tableView: NSTableView) -> Int { headings.count }
    func tableView(_ view: NSTableView, viewFor column: NSTableColumn?, row: Int) -> NSView? {
        guard row < headings.count else { return nil }
        let h = headings[row], top = headings.map(\.level).min() ?? 1
        let cell = SidebarCell.reuse(in: view, id: "heading")
        cell.show(h.title, symbol: nil, more: "", indent: CGFloat(h.level - top) * 12)
        cell.toolTip = h.title
        return cell
    }

    @objc private func headingClicked(_ sender: Any?) {
        let row = outline.clickedRow >= 0 ? outline.clickedRow : outline.selectedRow
        guard row >= 0, row < headings.count else { markHeading(); return }
        owner?.goTo(line: headings[row].line)
    }
}

/// A row: a symbol (or none), the name, and a word at the end of the row.
final class SidebarCell: NSTableCellView {
    private let name = NSTextField(labelWithString: ""), more = NSTextField(labelWithString: ""), icon = NSImageView()
    /// On a row that is selected in a strong colour the icon has the colour of its text.
    private(set) var tint: NSColor? { didSet { colourIcon() } }
    override var backgroundStyle: NSView.BackgroundStyle { didSet { colourIcon() } }
    private func colourIcon() { icon.contentTintColor = backgroundStyle == .emphasized ? nil : tint }
    private var leading: NSLayoutConstraint!, iconWidth: NSLayoutConstraint!, gap: NSLayoutConstraint!

    static func reuse(in list: NSTableView, id: String) -> SidebarCell {
        let id = NSUserInterfaceItemIdentifier(id)
        if let old = list.makeView(withIdentifier: id, owner: nil) as? SidebarCell { return old }
        let new = SidebarCell(frame: .zero)
        new.identifier = id
        return new
    }

    override init(frame: NSRect) {
        super.init(frame: frame)
        name.lineBreakMode = .byTruncatingTail
        name.setContentCompressionResistancePriority(.init(1), for: .horizontal)
        more.font = .systemFont(ofSize: NSFont.smallSystemFontSize)
        more.textColor = .secondaryLabelColor
        for v in [icon, name, more] as [NSView] { v.translatesAutoresizingMaskIntoConstraints = false; addSubview(v) }
        textField = name
        imageView = icon
        leading = icon.leadingAnchor.constraint(equalTo: leadingAnchor)
        iconWidth = icon.widthAnchor.constraint(equalToConstant: 18)
        gap = name.leadingAnchor.constraint(equalTo: icon.trailingAnchor, constant: 5)
        NSLayoutConstraint.activate([leading, iconWidth, gap, icon.centerYAnchor.constraint(equalTo: centerYAnchor), name.centerYAnchor.constraint(equalTo: centerYAnchor),
                                     more.centerYAnchor.constraint(equalTo: centerYAnchor), more.leadingAnchor.constraint(greaterThanOrEqualTo: name.trailingAnchor, constant: 6),
                                     more.trailingAnchor.constraint(equalTo: trailingAnchor, constant: -2)])
    }

    required init?(coder: NSCoder) { fatalError("not used") }

    /// `mark`: a drawing in place of the symbol; `tint`: its colour, nil = the list's own.
    func show(_ text: String, symbol: String?, mark: NSImage? = nil, tint: NSColor? = nil, more word: String, indent: CGFloat) {
        name.stringValue = text
        more.stringValue = word
        icon.image = mark ?? symbol.flatMap { NSImage(systemSymbolName: $0, accessibilityDescription: nil) }
        self.tint = tint
        iconWidth.constant = symbol == nil ? 0 : 18
        gap.constant = symbol == nil ? 0 : 5
        leading.constant = indent
    }
}
