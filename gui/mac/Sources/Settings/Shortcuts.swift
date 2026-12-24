import Cocoa

/// The keys of the commands, with a person's own ones. A command has the key of `gui/web/commands.json` until the setting `shortcut.<id>` holds
/// another ("⌥⌘B", "option+cmd+b", "F5", or "none"). The switch between text and studio keeps its older setting, `keySwitchMode`.
/// A key that another command of the same kind of window has is refused, and the table's key stays. The page has the same rule (`inForce` in
/// `gui/web/js/keys.js`); `tests/fixtures/shortcut-cases.json` holds what both must answer (`--smoke-keys`).
enum Shortcuts {
    struct Row { let id: String; let title: String; let menu: String; let key: String; let kinds: [String]?; let setting: String }

    static let none = "none"
    /// Keys that are no command's, but in use: the tabs' (Window > Select Tab).
    static let taken = (1...8).map { "⌘\($0)" }

    /// Every command of this app that can have a key, in the order of the menus.
    static let rows: [Row] = {
        let table = CommandTable.shared
        return table.menus.flatMap { menu in
            menu.items.compactMap { id in
                guard let c = table.commands[id], table.action(id) != nil else { return nil }
                let standard = c.key ?? c.setting.flatMap { s in Settings.texts.first { $0.key == s }?.value } ?? ""
                return Row(id: id, title: c.title, menu: menu.title, key: standard, kinds: c.kinds, setting: c.setting ?? "shortcut." + id)
            }
        }
    }()

    static func row(setting: String) -> Row? { rows.first { $0.setting == setting } }

    // MARK: writing a key

    private static let signs: [(sign: Character, words: [String])] = [("⌃", ["control", "ctrl"]), ("⌥", ["option", "opt", "alt"]), ("⇧", ["shift"]), ("⌘", ["command", "cmd"])]
    private static let named = ["return": "Return", "enter": "Return", "↩": "Return", "tab": "Tab", "⇥": "Tab", "space": "Space", "up": "Up", "↑": "Up", "down": "Down", "↓": "Down"]
        .merging((1...12).map { ("f\($0)", "F\($0)") }) { a, _ in a }

    /// A key as the table writes it ("⇧⌘S", "⌘Return"), from signs or words; nil when it is none, or one that would be typed into the text.
    static func written(_ text: String) -> String? {
        var rest = Substring(text.trimmingCharacters(in: .whitespaces)), mods = Set<Character>(), key: String?
        while let first = rest.first, signs.contains(where: { $0.sign == first }) { mods.insert(first); rest.removeFirst() }
        if let last = rest.last, "+-".contains(last) { key = String(last); rest.removeLast() }        // these two also stand between the words
        for part in rest.split(whereSeparator: { "+- ".contains($0) }).map(String.init) {
            if let mod = signs.first(where: { $0.words.contains(part.lowercased()) }) { mods.insert(mod.sign); continue }
            guard key == nil, let one = named[part.lowercased()] ?? (part.count == 1 ? part.uppercased() : nil) else { return nil }
            key = one
        }
        guard let key, !mods.subtracting(["⇧"]).isEmpty || (key.count > 1 && key.hasPrefix("F")) else { return nil }
        return String(signs.map(\.sign).filter(mods.contains)) + key
    }

    /// For people: ⌘↩ instead of ⌘Return.
    static func label(_ key: String) -> String {
        [("Return", "↩"), ("Tab", "⇥"), ("Up", "↑"), ("Down", "↓")].reduce(key) { $0.replacingOccurrences(of: $1.0, with: $1.1) }
    }

    /// The key that was pressed. A Latin letter or a sign counts as the keyboard writes it; on a Russian layout, or for a sign with Shift, its place counts.
    static func pressed(_ e: NSEvent) -> String? {
        let f = e.modifierFlags, mods = [(NSEvent.ModifierFlags.control, "⌃"), (.option, "⌥"), (.shift, "⇧"), (.command, "⌘")].filter { f.contains($0.0) }.map(\.1).joined()
        var key = [36: "Return", 76: "Return", 48: "Tab", 49: "Space", 126: "Up", 125: "Down"][Int(e.keyCode)]
        if key == nil, let c = e.charactersIgnoringModifiers?.uppercased(), c.count == 1, let v = c.unicodeScalars.first?.value {
            if (65...90).contains(v) || (!f.contains(.shift) && (33...96).contains(v)) { key = c }
        }
        key = key ?? PopShortcut.keys.first { $0.value == UInt32(e.keyCode) }?.key
        return key.flatMap { written(mods + $0) }
    }

    // MARK: the keys in force

    /// Command -> key ("" = none), and for each own key that is not taken over why: "" (no key), the taken key, or the other command.
    static func inForce(_ commands: [(id: String, key: String, kinds: [String]?)], own: [String: String], taken: [String]) -> (keys: [String: String], refused: [String: String]) {
        let table = Dictionary(uniqueKeysWithValues: commands.map { ($0.id, $0.key) })
        var keys = table, refused: [String: String] = [:]
        for c in commands {
            guard let text = own[c.id]?.trimmingCharacters(in: .whitespaces) else { continue }
            if text.lowercased() == none { keys[c.id] = ""; continue }
            guard let key = written(text) else { refused[c.id] = ""; continue }
            if taken.contains(key) { refused[c.id] = key } else { keys[c.id] = key }
        }
        func mine(_ id: String) -> Bool { keys[id] != "" && keys[id] != table[id] }
        func clash() -> (String, String)? {
            var holders: [String: [Int]] = [:]
            for (i, c) in commands.enumerated() { if let k = keys[c.id], !k.isEmpty { holders[k, default: []].append(i) } }
            for (i, c) in commands.enumerated() where mine(c.id) {
                for j in holders[keys[c.id]!]! where j != i && !(mine(commands[j].id) && j > i) {
                    if c.kinds == nil || commands[j].kinds == nil || !Set(c.kinds!).isDisjoint(with: commands[j].kinds!) { return (c.id, commands[j].id) }
                }
            }
            return nil
        }
        while let (id, other) = clash() { refused[id] = other; keys[id] = table[id] }     // back to the table's key, which may meet another own one
        return (keys, refused)
    }

    /// The own keys that are stored, by command.
    static func own(_ read: (String) -> String? = { Settings.store.string(forKey: $0) }) -> [String: String] {
        Dictionary(uniqueKeysWithValues: rows.compactMap { r in read(r.setting).flatMap { $0.isEmpty ? nil : (r.id, $0) } })
    }

    static func current(_ own: [String: String]? = nil) -> (keys: [String: String], refused: [String: String]) {
        inForce(rows.map { ($0.id, $0.key, $0.kinds) }, own: own ?? self.own(), taken: taken)
    }

    /// Why these changes (setting -> key, nil = back to the table's) cannot be made, in a sentence; nil when they can. A change that would take the key
    /// of another command's own choice is refused too, so nothing that was chosen before stops working.
    static func objection(_ changes: [String: String?], own before: [String: String]? = nil) -> String? {
        let before = before ?? own()
        var after = before
        for (setting, key) in changes { if let r = row(setting: setting) { after[r.id] = key } }
        let was = current(before).refused, now = current(after).refused
        for r in rows {
            guard let why = now[r.id], was[r.id] == nil || changes.keys.contains(r.setting) else { continue }
            if why.isEmpty { return "“\(after[r.id] ?? "")” is no shortcut: a key with Control, Option or Command, such as ⌥⌘B or option+cmd+b, a function key, or none." }
            if taken.contains(why) { return "\(label(why)) picks a tab (Window > Select Tab)." }
            let holder = rows.first { $0.id == why }, other = changes.keys.contains(r.setting) ? holder : r           // the one that is not being changed
            let key = written(after[r.id] ?? "") ?? ""
            return "\(label(key)) is already the shortcut of “\(other?.title ?? why)” (\(other?.menu ?? ""))."
        }
        return nil
    }
}

/// A button that shows a command's key. A click waits for a new one: the keys pressed next are taken whatever they mean elsewhere; Esc leaves it,
/// Delete takes the key away. Then it sends its action, with the answer in `chosen`.
final class KeyField: NSButton {
    private(set) var chosen: String?
    private var shown = "", monitor: Any?
    var waits: Bool { monitor != nil }

    convenience init() {
        self.init(title: "", target: nil, action: nil)
        bezelStyle = .rounded
        widthAnchor.constraint(equalToConstant: 130).isActive = true
    }

    func show(_ key: String) { shown = key; if !waits { title = key.isEmpty ? "–" : Shortcuts.label(key) } }

    override func mouseDown(with event: NSEvent) { waits ? leave() : wait() }
    override func performClick(_ sender: Any?) { waits ? leave() : wait() }

    func wait() {
        title = "Press the keys"
        monitor = NSEvent.addLocalMonitorForEvents(matching: [.keyDown, .leftMouseDown]) { [weak self] e in
            guard let self else { return e }
            if e.type == .keyDown, e.window === self.window { self.take(e); return nil }
            if e.window !== self.window || !self.bounds.contains(self.convert(e.locationInWindow, from: nil)) { self.leave() }        // a click elsewhere
            return e
        }
    }

    func leave() {
        if let monitor { NSEvent.removeMonitor(monitor) }
        monitor = nil
        show(shown)
    }

    func take(_ e: NSEvent) {
        let bare = e.modifierFlags.intersection([.control, .option, .shift, .command]).isEmpty
        if bare, e.keyCode == 53 { leave(); return }
        guard let key = bare && [51, 117].contains(e.keyCode) ? Shortcuts.none : Shortcuts.pressed(e) else { NSSound.beep(); return }
        chosen = key
        leave()
        _ = sendAction(action, to: target)
    }

    override func viewWillMove(toWindow new: NSWindow?) { super.viewWillMove(toWindow: new); if new == nil { leave() } }
}
