import Cocoa

/// The Settings window (⌘,): the pages in a list at the left with a search field over them, one page or what a search found at the right. Nothing in it is
/// written by hand: rows come from the tables in `Settings`, `Shortcuts` and `Palette`, their words from `SettingsWords`, so a setting added there appears
/// here and the shell (`defaults write`, `--settings`) and the window cannot drift apart. A change is written at once (no OK button) and applied to
/// the open windows. The window keeps its size whatever page it shows, and no control moves another.
final class PreferencesController: NSWindowController, NSTableViewDataSource, NSTableViewDelegate, NSSearchFieldDelegate {
    static let shared = PreferencesController()
    static let tabs = SettingsWords.pages.map(\.id)

    /// Every control by name, for refreshing it and for the smoke test: a setting's key, `category.<role>`,
    /// `color.<role>.light`, `color.<role>.dark`, `reset.<role>`, `restore.<tab>`.
    private(set) var controls: [String: NSControl] = [:]

    /// The headless check captures the validation message without presenting a modal alert.
    var validationAlert: ((String) -> Void)?

    static let size = NSSize(width: 780, height: 580), side: CGFloat = 190, margin: CGFloat = 20
    static let rowWidth = size.width - side - 1 - 2 * margin
    private(set) var pages: [SettingsPage] = []
    private(set) var shown = SettingsWords.pages[0].id
    let search = NSSearchField(), list = NSTableView(), scroll = NSScrollView(), nothing = NSTextField(labelWithString: "")

    init() {
        let window = NSWindow(contentRect: NSRect(origin: .zero, size: PreferencesController.size), styleMask: [.titled, .closable, .resizable], backing: .buffered, defer: false)
        window.title = "Settings"
        window.isReleasedWhenClosed = false
        window.contentMinSize = NSSize(width: PreferencesController.size.width, height: 360)
        window.contentMaxSize = NSSize(width: PreferencesController.size.width, height: 4000)
        super.init(window: window)
        pages = SettingsWords.pages.map(page)
        layOut(in: window)
        refresh()
        arrange()
    }

    required init?(coder: NSCoder) { fatalError("not used") }

    private func layOut(in window: NSWindow) {
        search.placeholderString = "Search"
        search.delegate = self
        search.setAccessibilityLabel("Search the settings")
        let column = NSTableColumn(identifier: name("page"))
        column.width = PreferencesController.side - 20
        list.addTableColumn(column)
        list.columnAutoresizingStyle = .lastColumnOnlyAutoresizingStyle
        list.headerView = nil
        list.style = .sourceList
        list.rowHeight = 28
        list.backgroundColor = .clear
        list.dataSource = self
        list.delegate = self
        list.target = self
        list.action = #selector(pageClicked(_:))
        list.setAccessibilityLabel("Settings")
        let listScroll = NSScrollView()
        listScroll.documentView = list
        listScroll.drawsBackground = false
        listScroll.hasVerticalScroller = true
        listScroll.autohidesScrollers = true
        let ground = NSVisualEffectView()
        ground.material = .sidebar
        let line = NSBox()
        line.boxType = .separator

        let all = NSStackView(views: pages)
        all.orientation = .vertical
        all.alignment = .leading
        all.spacing = 28
        let document = PreferencesPage()
        document.addSubview(all)
        scroll.documentView = document
        scroll.drawsBackground = false
        scroll.hasVerticalScroller = true
        scroll.autohidesScrollers = true
        nothing.textColor = .secondaryLabelColor
        nothing.alignment = .center
        nothing.lineBreakMode = .byTruncatingMiddle

        let content = NSView(), m = PreferencesController.margin
        for v in [ground, line, scroll, nothing] as [NSView] { v.translatesAutoresizingMaskIntoConstraints = false; content.addSubview(v) }
        for v in [search, listScroll] as [NSView] { v.translatesAutoresizingMaskIntoConstraints = false; ground.addSubview(v) }
        for v in [all, document] as [NSView] { v.translatesAutoresizingMaskIntoConstraints = false }
        NSLayoutConstraint.activate([
            ground.leadingAnchor.constraint(equalTo: content.leadingAnchor), ground.topAnchor.constraint(equalTo: content.topAnchor), ground.bottomAnchor.constraint(equalTo: content.bottomAnchor),
            ground.widthAnchor.constraint(equalToConstant: PreferencesController.side),
            search.topAnchor.constraint(equalTo: ground.topAnchor, constant: 12), search.leadingAnchor.constraint(equalTo: ground.leadingAnchor, constant: 12), search.trailingAnchor.constraint(equalTo: ground.trailingAnchor, constant: -12),
            listScroll.topAnchor.constraint(equalTo: search.bottomAnchor, constant: 8), listScroll.leadingAnchor.constraint(equalTo: ground.leadingAnchor), listScroll.trailingAnchor.constraint(equalTo: ground.trailingAnchor),
            listScroll.bottomAnchor.constraint(equalTo: ground.bottomAnchor),
            line.leadingAnchor.constraint(equalTo: ground.trailingAnchor), line.topAnchor.constraint(equalTo: content.topAnchor), line.bottomAnchor.constraint(equalTo: content.bottomAnchor), line.widthAnchor.constraint(equalToConstant: 1),
            scroll.leadingAnchor.constraint(equalTo: line.trailingAnchor), scroll.trailingAnchor.constraint(equalTo: content.trailingAnchor), scroll.topAnchor.constraint(equalTo: content.topAnchor), scroll.bottomAnchor.constraint(equalTo: content.bottomAnchor),
            document.leadingAnchor.constraint(equalTo: scroll.contentView.leadingAnchor), document.topAnchor.constraint(equalTo: scroll.contentView.topAnchor), document.widthAnchor.constraint(equalToConstant: PreferencesController.rowWidth + 2 * m),
            all.leadingAnchor.constraint(equalTo: document.leadingAnchor, constant: m), all.topAnchor.constraint(equalTo: document.topAnchor, constant: m), all.bottomAnchor.constraint(equalTo: document.bottomAnchor, constant: -m),
            all.widthAnchor.constraint(equalToConstant: PreferencesController.rowWidth),
            nothing.centerXAnchor.constraint(equalTo: scroll.centerXAnchor), nothing.topAnchor.constraint(equalTo: scroll.topAnchor, constant: 120), nothing.widthAnchor.constraint(lessThanOrEqualToConstant: PreferencesController.rowWidth),
        ])
        window.contentView = content
        window.setContentSize(PreferencesController.size)
        window.initialFirstResponder = search
    }

    /// Shows the page of that name (false: there is none).
    @discardableResult func select(tab: String) -> Bool {
        guard PreferencesController.tabs.contains(tab) else { return false }
        search.stringValue = ""
        shown = tab
        arrange()
        return true
    }

    /// Opens the window, on the page named (one of `tabs`) or on the one that was last shown. The app is brought forward too: a menu-bar
    /// icon's item is used while another app is in front and no Colophon window exists, and an inactive app's window opens hidden behind.
    func show(tab: String? = nil) {
        if let tab { select(tab: tab) }
        if window?.isVisible != true { window?.center() }
        showWindow(nil)
        window?.makeKeyAndOrderFront(nil)
        NSApp.activate(ignoringOtherApps: true)
    }

    // MARK: the page shown, or what a search found

    func controlTextDidChange(_ obj: Notification) { if obj.object as? NSSearchField === search { arrange() } }
    /// Edit > Find: here it is the search field.
    override func performTextFinderAction(_ sender: Any?) { window?.makeFirstResponder(search) }

    private func arrange() {
        let words = search.stringValue.lowercased().split(separator: " ").map(String.init)
        for page in pages { page.arrange(words, shown: page.id == shown) }
        nothing.stringValue = words.isEmpty || pages.contains { !$0.isHidden } ? "" : "No setting for “\(search.stringValue)”"
        nothing.isHidden = nothing.stringValue.isEmpty
        let row = PreferencesController.tabs.firstIndex(of: shown) ?? 0
        if words.isEmpty { if list.selectedRow != row { list.selectRowIndexes([row], byExtendingSelection: false) } } else { list.deselectAll(nil) }
        scroll.documentView?.layoutSubtreeIfNeeded()
        scroll.contentView.scroll(to: .zero)
        scroll.reflectScrolledClipView(scroll.contentView)
    }

    func numberOfRows(in tableView: NSTableView) -> Int { SettingsWords.pages.count }

    func tableView(_ tableView: NSTableView, viewFor tableColumn: NSTableColumn?, row: Int) -> NSView? {
        let page = SettingsWords.pages[row], cell = NSTableCellView()
        let picture = NSImageView(image: NSImage(systemSymbolName: page.symbol, accessibilityDescription: nil) ?? NSImage()), title = NSTextField(labelWithString: page.title)
        for v in [picture, title] as [NSView] { v.translatesAutoresizingMaskIntoConstraints = false; cell.addSubview(v) }
        NSLayoutConstraint.activate([
            picture.leadingAnchor.constraint(equalTo: cell.leadingAnchor, constant: 2), picture.widthAnchor.constraint(equalToConstant: 20), picture.centerYAnchor.constraint(equalTo: cell.centerYAnchor),
            title.leadingAnchor.constraint(equalTo: picture.trailingAnchor, constant: 7), title.trailingAnchor.constraint(equalTo: cell.trailingAnchor), title.centerYAnchor.constraint(equalTo: cell.centerYAnchor),
        ])
        cell.imageView = picture
        cell.textField = title
        return cell
    }

    func tableViewSelectionDidChange(_ notification: Notification) {
        guard list.selectedRow >= 0, SettingsWords.pages[list.selectedRow].id != shown || !search.stringValue.isEmpty else { return }
        select(tab: SettingsWords.pages[list.selectedRow].id)
    }
    /// A click on the page that was shown before a search selects nothing new, so the table does not tell of it.
    @objc private func pageClicked(_ sender: Any?) { if list.clickedRow >= 0 { select(tab: SettingsWords.pages[list.clickedRow].id) } }

    // MARK: building

    private func name(_ s: String) -> NSUserInterfaceItemIdentifier { NSUserInterfaceItemIdentifier(s) }

    private func register(_ c: NSControl, _ key: String, tip: String? = nil) {
        c.identifier = name(key)
        c.target = self
        c.action = #selector(controlChanged(_:))
        c.toolTip = tip
        controls[key] = c
    }

    private func page(_ p: SettingsWords.Page) -> SettingsPage {
        var rows: [(key: String, rare: Bool, row: SettingsRow)] = []
        for text in Settings.texts where text.tab == p.id && Shortcuts.row(setting: text.key) == nil { rows.append((text.key, SettingsWords.advanced(text), row(text))) }
        for item in Settings.items where item.tab == p.id { rows.append((item.key, SettingsWords.advanced(item), row(item))) }
        var left = rows.filter { !$0.rare }, named: [SettingsGroup] = []
        for g in SettingsWords.groups[p.id] ?? [] {
            named.append(SettingsGroup(g.title, g.keys.compactMap { key in left.first { $0.key == key }?.row }))
            left.removeAll { g.keys.contains($0.key) }
        }
        var groups = (left.isEmpty ? [] : [SettingsGroup("", left.map(\.row))]) + named
        if p.id == "Shortcuts" { groups += shortcutGroups() }
        if p.id == "Colours" { groups.append(rolesGroup()) }
        let rare = rows.filter(\.rare).map(\.row)
        let restore = NSButton(title: "Restore Defaults", target: nil, action: nil)
        register(restore, "restore." + p.id, tip: "Everything on this page goes back to what Colophon came with")
        return SettingsPage(p, groups, rare.isEmpty ? nil : SettingsGroup("", rare), restore)
    }

    private func menu(_ titles: [String]) -> NSPopUpButton {
        let p = NSPopUpButton(frame: .zero, pullsDown: false)
        p.addItems(withTitles: titles)
        return p
    }

    private func row(_ item: Settings.Item) -> SettingsRow {
        let control: NSControl, width: CGFloat
        switch item.kind {
        case .flag:
            let s = NSSwitch()
            s.controlSize = .mini
            (control, width) = (s, 32)
        case .number:
            let f = NSTextField(string: "")
            f.alignment = .right
            (control, width) = (f, 76)
        case .choice(let values):
            (control, width) = (menu(SettingsWords.names[item.key] ?? values.map(Settings.formatNumber)), 200)
        }
        register(control, item.key, tip: item.key)
        var sentence = SettingsWords.sentence(item.key, item.help)
        if !item.live, SettingsWords.said[item.key] == nil { sentence += " From the next window on." }
        return SettingsRow(SettingsWords.label(item.key, item.label), sentence, [(control, width)], also: item.key + " " + item.label)
    }

    private func row(_ text: Settings.Text) -> SettingsRow {
        let control: NSControl, width: CGFloat
        switch text.kind {
        case .free:
            (control, width) = (NSTextField(string: ""), 220)
        case .themes, .fonts, .options:
            (control, width) = (menu([]), 200)
        case .hotkey:
            (control, width) = (NSTextField(string: ""), 110)
        }
        (control as? NSTextField)?.cell?.isScrollable = true
        register(control, text.key, tip: text.key)
        return SettingsRow(SettingsWords.label(text.key, text.label), SettingsWords.sentence(text.key, text.help), [(control, width)], also: text.key + " " + text.label)
    }

    /// A row for each command that can have a key, under the name of its menu.
    private func shortcutGroups() -> [SettingsGroup] {
        let windows = ["text": "text", "pdf": "PDF", "html": "HTML", "studio": "studio"]
        var groups: [(String, [SettingsRow])] = []
        for r in Shortcuts.rows {
            let field = KeyField()
            register(field, r.setting, tip: "Click, then press the new shortcut. Esc leaves it as it is, Delete takes it away.")
            field.setAccessibilityLabel("Shortcut of \(r.title)")
            let back = NSButton(title: "Default", target: nil, action: nil)
            register(back, "default." + r.setting, tip: r.key.isEmpty ? "back to no shortcut" : "back to \(Shortcuts.label(r.key))")
            back.controlSize = .small
            let kinds = r.kinds.map { "In \($0.compactMap { windows[$0] }.joined(separator: ", ")) windows." } ?? ""
            let row = SettingsRow(SettingsWords.label(r.setting, r.title), kinds, [(back, 62), (field, 130)], also: r.menu + " shortcut key")
            if groups.last?.0 != r.menu { groups.append((r.menu, [])) }
            groups[groups.count - 1].1.append(row)
        }
        return groups.map { SettingsGroup($0.0, $0.1) }
    }

    private func refreshShortcuts() {
        let keys = Shortcuts.current().keys, own = Shortcuts.own()
        for r in Shortcuts.rows {
            (controls[r.setting] as? KeyField)?.show(keys[r.id] ?? "")
            controls["default." + r.setting]?.isHidden = own[r.id] == nil
        }
    }

    /// A row for each role of the colouring and for the marks beside the text: the category it takes its colour from, its two colours, and the way back.
    private func rolesGroup() -> SettingsGroup {
        let widths: [CGFloat] = [130, 44, 44, 54]
        func column(_ s: String) -> NSTextField { let l = NSTextField(labelWithString: s); l.font = .systemFont(ofSize: 11); l.textColor = .secondaryLabelColor; l.alignment = s.hasPrefix("As") ? .left : .center; return l }
        var rows = [SettingsRow("", "", [(column("As the theme's"), widths[0]), (column("Light"), widths[1]), (column("Dark"), widths[2]), (NSView(), widths[3])], also: "")]
        func wells(_ key: String) -> [(NSView, CGFloat)] {
            let light = NSColorWell(), dark = NSColorWell(), reset = NSButton(title: "Reset", target: nil, action: nil)
            register(light, "color.\(key).light", tip: "Its colour while the system is light")
            register(dark, "color.\(key).dark", tip: "Its colour while the system is dark")
            register(reset, "reset." + key, tip: "Back to the theme's colour")
            reset.controlSize = .small
            return [(light, widths[1]), (dark, widths[2]), (reset, widths[3])]
        }
        for role in Palette.roles {
            let category = menu(Theme.categoryNames + ["text"])
            category.item(withTitle: "text")?.title = "plain text"
            category.lastItem?.representedObject = "text"
            register(category, "category." + role.key, tip: "Which of the theme's colours it takes; plain text gives it none")
            rows.append(SettingsRow(SettingsWords.roles[role.key] ?? role.key, "", [(category, widths[0])] + wells(role.key), also: "colour color \(role.key) \(role.help)"))
        }
        for mark in Palette.marks { rows.append(SettingsRow(mark.title, "", wells(mark.key), also: "colour color \(mark.key)")) }
        return SettingsGroup("Colours", rows)
    }

    // MARK: showing the current values

    /// Shows what is stored (or the default) in every control; called at the start and after a reset.
    func refresh() {
        for item in Settings.items {
            guard let c = controls[item.key] else { continue }
            let v = Settings.number(item.key)
            switch item.kind {
            case .flag: (c as? NSSwitch)?.state = v != 0 ? .on : .off
            case .number: (c as? NSTextField)?.stringValue = Settings.formatNumber(v)
            case .choice(let values): (c as? NSPopUpButton)?.selectItem(at: values.firstIndex(of: v) ?? 0)
            }
        }
        for text in Settings.texts {
            guard let c = controls[text.key] else { continue }
            let now = Settings.string(text.key)
            switch text.kind {
            case .free: (c as? NSTextField)?.stringValue = now
            case .themes: fill(c as? NSPopUpButton, Theme.available(), select: now)
            case .fonts: fill(c as? NSPopUpButton, monospacedFamilies(), select: now)
            case .options(let names): fill(c as? NSPopUpButton, names, select: now, said: SettingsWords.options[text.key] ?? [:])
            case .hotkey: (c as? NSTextField)?.stringValue = now
            }
        }
        refreshShortcuts()
        refreshRoles()
    }

    private func fill(_ popup: NSPopUpButton?, _ names: [String], select now: String, said: [String: String] = [:]) {
        guard let popup else { return }
        popup.removeAllItems()
        for value in names.contains(now) ? names : [now] + names {   // a value that is not on disk is still shown
            popup.addItem(withTitle: said[value] ?? value)
            popup.lastItem?.representedObject = value
            if value == now { popup.select(popup.lastItem) }
        }
    }

    private func refreshRoles() {
        for role in Palette.roles {
            let menu = controls["category." + role.key] as? NSPopUpButton, category = Palette.category(of: role)
            menu?.select(category == "text" ? menu?.lastItem : menu?.item(withTitle: category))
            controls["reset." + role.key]?.isHidden = ["color.", "category."].allSatisfy { Settings.store.object(forKey: $0 + role.key) == nil }
            (controls["color.\(role.key).light"] as? NSColorWell)?.color = Palette.resolved(role.key, dark: false)
            (controls["color.\(role.key).dark"] as? NSColorWell)?.color = Palette.resolved(role.key, dark: true)
        }
        for mark in Palette.marks {
            (controls["color.\(mark.key).light"] as? NSColorWell)?.color = Palette.resolved(mark.key, dark: false)
            (controls["color.\(mark.key).dark"] as? NSColorWell)?.color = Palette.resolved(mark.key, dark: true)
            controls["reset." + mark.key]?.isHidden = Settings.store.object(forKey: "color." + mark.key) == nil
        }
    }

    // MARK: changes

    @objc func controlChanged(_ sender: NSControl) {
        guard let id = sender.identifier?.rawValue else { return }
        if id.hasPrefix("restore.") { restore(String(id.dropFirst(8))); return }
        if id.hasPrefix("reset.") {
            let role = String(id.dropFirst(6))
            Settings.remove(["color." + role, "category." + role])
            refreshRoles()
            return
        }
        if let setting = id.hasPrefix("default.") ? String(id.dropFirst(8)) : Shortcuts.row(setting: id)?.setting {
            let key = (sender as? KeyField)?.chosen
            if let why = Shortcuts.objection([setting: key]) { say("The shortcut stays as it was", why) }
            else { Settings.set(setting, key == Shortcuts.row(setting: setting)?.key ? nil : key) }
            refreshShortcuts()
            return
        }
        if id.hasPrefix("category.") {
            let role = Palette.roles.first { $0.key == String(id.dropFirst(9)) }!
            let item = (sender as? NSPopUpButton)?.selectedItem, chosen = item?.representedObject as? String ?? item?.title ?? role.category
            Settings.remove(["color." + role.key])   // a colour of its own would hide the category
            Settings.set(id, chosen == role.category ? nil : chosen)
            refreshRoles()
            return
        }
        if id.hasPrefix("color.") {
            let parts = id.split(separator: ".").map(String.init)   // color, role, light|dark
            guard parts.count == 3, let light = controls["color.\(parts[1]).light"] as? NSColorWell,
                  let dark = controls["color.\(parts[1]).dark"] as? NSColorWell else { return }
            Settings.set("color." + parts[1], "\(Palette.hex(light.color)),\(Palette.hex(dark.color))")
            controls["reset." + parts[1]]?.isHidden = false
            return
        }
        if let item = Settings.items.first(where: { $0.key == id }) {
            switch item.kind {
            case .flag: Settings.set(id, (sender as? NSSwitch)?.state == .on ? 1 : 0)
            case .number:
                let text = (sender as? NSTextField)?.stringValue ?? ""
                let value = Double(text.trimmingCharacters(in: .whitespaces)) ?? .nan
                if let error = Settings.numericError(id, value) {
                    say("Invalid setting", error)
                    refresh()
                } else { Settings.set(id, value) }
            case .choice(let values):
                Settings.set(id, values[(sender as? NSPopUpButton)?.indexOfSelectedItem ?? 0])
            }
            return
        }
        if let text = Settings.texts.first(where: { $0.key == id }) {
            var value = (sender as? NSPopUpButton)?.selectedItem?.representedObject as? String ?? (sender as? NSTextField)?.stringValue ?? ""
            if case .hotkey = text.kind, !value.isEmpty {   // a shortcut is stored in its written-out form, or not at all
                if value.lowercased() == "none" { value = "none" }
                else if let shortcut = PopShortcut.parse(value) { value = shortcut.label }
                else { NSSound.beep(); refresh(); return }   // a wrong entry goes back to what is stored
            }
            Settings.set(id, value.isEmpty ? nil : value)
            if id.hasPrefix("theme") { refreshRoles() }
        }
    }

    private func say(_ title: String, _ text: String) {
        if let validationAlert { validationAlert(text); return }
        let alert = NSAlert(); alert.messageText = title; alert.informativeText = text
        alert.runModal()
    }

    /// Back to the defaults for everything on one tab.
    private func restore(_ tab: String) {
        // Let the running app unregister its own login item before the key disappears. An absent key means the user manages it.
        if tab == "Popup", Settings.store.object(forKey: "popLaunchAtLogin") != nil, Settings.flag("popLaunchAtLogin") {
            Settings.set("popLaunchAtLogin", 0)
        }
        var keys = Settings.items.filter { $0.tab == tab }.map(\.key) + Settings.texts.filter { $0.tab == tab }.map(\.key)
        if tab == "Shortcuts" { keys += Shortcuts.rows.map(\.setting) }
        if tab == "Colours" { keys += Palette.roles.flatMap { ["color." + $0.key, "category." + $0.key] } + Palette.marks.map { "color." + $0.key } }
        Settings.remove(keys)
        refresh()
    }
}

/// A page: what the Settings window scrolls, flipped, so that it starts at the top.
final class PreferencesPage: NSView {
    override var isFlipped: Bool { true }
}


/// One setting: its name with a sentence under it at the left, its controls at the right, each in a place of a fixed width, so that nothing moves when
/// one of them appears or a menu is filled.
final class SettingsRow: NSView {
    let said: String
    private let line = NSBox()
    var ruled = true { didSet { line.isHidden = !ruled } }

    init(_ label: String, _ sentence: String, _ controls: [(NSView, CGFloat)], also: String) {
        said = [label, sentence, also].joined(separator: " ").lowercased()
        super.init(frame: .zero)
        let title = NSTextField(wrappingLabelWithString: label), note = NSTextField(wrappingLabelWithString: sentence)
        note.font = .systemFont(ofSize: 11)
        note.textColor = .secondaryLabelColor
        line.boxType = .separator
        let gap: CGFloat = 8, pad: CGFloat = 12, taken = controls.map(\.1).reduce(0, +) + gap * CGFloat(controls.count - 1), room = PreferencesController.rowWidth - 2 * pad - 16 - taken
        for v in [line, title] + (sentence.isEmpty ? [] : [note]) + controls.map(\.0) { v.translatesAutoresizingMaskIntoConstraints = false; addSubview(v) }
        var all = [
            widthAnchor.constraint(equalToConstant: PreferencesController.rowWidth), heightAnchor.constraint(greaterThanOrEqualToConstant: label.isEmpty ? 24 : 36),
            line.topAnchor.constraint(equalTo: topAnchor), line.leadingAnchor.constraint(equalTo: leadingAnchor, constant: pad), line.trailingAnchor.constraint(equalTo: trailingAnchor, constant: -pad), line.heightAnchor.constraint(equalToConstant: 1),
            title.leadingAnchor.constraint(equalTo: leadingAnchor, constant: pad), title.widthAnchor.constraint(equalToConstant: room),
        ]
        title.preferredMaxLayoutWidth = room
        note.preferredMaxLayoutWidth = room
        if sentence.isEmpty { all += [title.centerYAnchor.constraint(equalTo: centerYAnchor), title.topAnchor.constraint(greaterThanOrEqualTo: topAnchor, constant: 8)] }
        else {
            all += [title.topAnchor.constraint(equalTo: topAnchor, constant: 8), note.topAnchor.constraint(equalTo: title.bottomAnchor, constant: 2), note.leadingAnchor.constraint(equalTo: title.leadingAnchor),
                    note.widthAnchor.constraint(equalToConstant: room), note.bottomAnchor.constraint(equalTo: bottomAnchor, constant: -9)]
        }
        var right = trailingAnchor, space = -pad
        for (v, width) in controls.reversed() {
            all += [v.trailingAnchor.constraint(equalTo: right, constant: space), v.centerYAnchor.constraint(equalTo: centerYAnchor), v.widthAnchor.constraint(equalToConstant: width)]
            if v is NSColorWell { all.append(v.heightAnchor.constraint(equalToConstant: 22)) }
            (right, space) = (v.leadingAnchor, -gap)
            if !label.isEmpty, v.accessibilityLabel()?.isEmpty != false { v.setAccessibilityLabel(label) }
        }
        NSLayoutConstraint.activate(all)
    }
    required init?(coder: NSCoder) { fatalError("not used") }
}

/// Rows in one frame, with a title over it or none.
final class SettingsGroup: NSStackView {
    let rows: [SettingsRow]
    private let title: NSTextField

    init(_ name: String, _ rows: [SettingsRow]) {
        self.rows = rows
        title = NSTextField(labelWithString: name)
        super.init(frame: .zero)
        title.font = .systemFont(ofSize: 13, weight: .semibold)
        let inside = NSStackView(views: rows), frame = SettingsFrame()
        inside.orientation = .vertical
        inside.spacing = 0
        inside.translatesAutoresizingMaskIntoConstraints = false
        frame.addSubview(inside)
        NSLayoutConstraint.activate([inside.topAnchor.constraint(equalTo: frame.topAnchor), inside.bottomAnchor.constraint(equalTo: frame.bottomAnchor), inside.leadingAnchor.constraint(equalTo: frame.leadingAnchor), inside.trailingAnchor.constraint(equalTo: frame.trailingAnchor)])
        orientation = .vertical
        alignment = .leading
        spacing = 7
        if !name.isEmpty { addArrangedSubview(title) }
        addArrangedSubview(frame)
    }
    required init?(coder: NSCoder) { fatalError("not used") }

    /// Hides the rows that lack one of the words, and itself when none is left. The title counts as a word of every row.
    func arrange(_ words: [String]) {
        for r in rows { r.isHidden = !words.allSatisfy { r.said.contains($0) || title.stringValue.lowercased().contains($0) } || (!words.isEmpty && r.said.trimmingCharacters(in: .whitespaces).isEmpty) }
        let seen = rows.filter { !$0.isHidden }
        for r in seen { r.ruled = r !== seen.first }
        isHidden = seen.isEmpty
    }
}

/// The ground and the hairline of a group.
final class SettingsFrame: NSView {
    override func draw(_ dirtyRect: NSRect) {
        let path = NSBezierPath(roundedRect: bounds.insetBy(dx: 0.5, dy: 0.5), xRadius: 8, yRadius: 8)
        NSColor.controlBackgroundColor.withAlphaComponent(0.6).setFill()
        path.fill()
        NSColor.separatorColor.setStroke()
        path.stroke()
    }
}

/// The groups of a page, those of Advanced behind their button, and the way back to the defaults. While something is searched for it shows its name and what
/// was found on it, Advanced or not.
final class SettingsPage: NSStackView {
    let id: String
    let groups: [SettingsGroup], rare: SettingsGroup?
    let advanced = NSButton(title: "Advanced", target: nil, action: nil)
    private let heading: NSTextField, restore: NSButton
    var open = false { didSet { rare?.isHidden = !open; advanced.image = NSImage(systemSymbolName: open ? "chevron.down" : "chevron.right", accessibilityDescription: open ? "open" : "closed") } }

    init(_ page: SettingsWords.Page, _ groups: [SettingsGroup], _ rare: SettingsGroup?, _ restore: NSButton) {
        id = page.id
        self.groups = groups
        self.rare = rare
        self.restore = restore
        heading = NSTextField(labelWithString: page.title)
        super.init(frame: .zero)
        heading.font = .systemFont(ofSize: 17, weight: .semibold)
        advanced.setButtonType(.momentaryChange)
        advanced.isBordered = false
        advanced.imagePosition = .imageLeading
        advanced.image = NSImage(systemSymbolName: "chevron.right", accessibilityDescription: nil)
        advanced.contentTintColor = .secondaryLabelColor
        advanced.target = self
        advanced.action = #selector(turn(_:))
        orientation = .vertical
        alignment = .leading
        spacing = 18
        for v in [heading] + groups + (rare.map { [advanced, $0] } ?? []) + [restore] { addArrangedSubview(v) }
        if rare != nil { setCustomSpacing(8, after: advanced) }
    }
    required init?(coder: NSCoder) { fatalError("not used") }

    @objc private func turn(_ sender: Any?) { open.toggle() }

    func arrange(_ words: [String], shown: Bool) {
        let searching = !words.isEmpty
        for g in groups { g.arrange(words) }
        rare?.arrange(words)
        if !searching, !open { rare?.isHidden = true }
        heading.isHidden = !searching
        advanced.isHidden = searching
        restore.isHidden = searching
        isHidden = searching ? (groups + [rare].compactMap { $0 }).allSatisfy(\.isHidden) : !shown
    }
}
