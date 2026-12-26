import Cocoa

/// The colours of the colouring, by ROLE. A role is what the editor recognises (a heading, a link, math...); a theme
/// colours CATEGORIES (CotEditor's ten: types, commands, keywords...); each role says which category it takes its colour from.
/// For a role the colour is, first found wins:
///   1. `color.<role>` in the app's UserDefaults ("#RRGGBB" or "#LIGHT,#DARK"),
///   2. the colour the theme gives to the role's category (`category.<role>` in UserDefaults replaces the category;
///      the word `text` means "the theme's plain text colour", which switches that colouring off),
///   3. the soft built-in pair below, used only when no theme file is found.
/// The theme for a light appearance is the `theme` setting, for a dark one `themeDark`. "Light" and "dark" are the system's, not the window's:
/// a window goes dark with a dark theme (`windowAppearance`), and must not take the other theme's colours because of it.
///   defaults write io.github.aliperdehan.pdfmdedit theme -string Dendrobates
///   defaults write io.github.aliperdehan.pdfmdedit category.math -string text
enum Palette {
    struct Role {
        let key: String
        let category: String
        let light: String
        let dark: String
        let help: String
    }

    // Categories (in the table) follow CotEditor's own Markdown and YAML syntaxes (headings = types, **bold** = commands, list markers and
    // quotes = keywords, link text = values, link targets = characters, code = strings, YAML keys = keywords), so a CotEditor
    // theme looks the same here. Math has no CotEditor colour; it takes `numbers` (CotEditor uses it for images).
    /// The roles are the syntax table's (`gui/web/syntax/syntaxes.json`): one list for this editor and the page's.
    static let roles: [Role] = SyntaxTable.shared.roles.map {
        Role(key: $0.key, category: $0.category, light: $0.light, dark: $0.dark, help: $0.help)
    }

    static func parse(_ hex: String) -> NSColor? { Theme.parseHex(hex) }

    private(set) static var lightTheme = Theme.load(named: Settings.string("theme"))
    private(set) static var darkTheme = Theme.load(named: Settings.string("themeDark")) ?? lightTheme

    /// What has a colour of its own beside the roles, and its name in the Settings window (`color.<key>`).
    static let marks: [(key: String, title: String)] = [("lineNumbers", "Line numbers"), ("outside", "Lines another program changed"), ("bothChanged", "Lines both of you changed"), ("pdfDesk", "Behind the pages of a PDF"),
                                                       ("fileText", "File list: texts"), ("fileData", "File list: data and pictures"), ("fileStyle", "File list: settings and styles"), ("fileResult", "File list: results")]

    /// Reads the theme settings again and forgets the colours worked out from them (after a setting changed).
    static func reload() {
        cache = [:]
        lightTheme = Theme.load(named: Settings.string("theme"))
        darkTheme = Theme.load(named: Settings.string("themeDark")) ?? lightTheme
    }

    /// The colour a role has in one appearance, for the Preferences window.
    static func resolved(_ key: String, dark: Bool) -> NSColor {
        var out = NSColor.textColor
        asking(dark: dark) {
            let c = key == "lineNumbers" ? lineNumbers ?? text : key == "outside" ? outside : key == "bothChanged" ? bothChanged : key == "pdfDesk" ? desk : FileIcons.table?.colours[key] != nil ? fileColour(key) : color(key)
            out = c.usingColorSpace(.sRGB) ?? .textColor
        }
        return out
    }

    static func hex(_ c: NSColor) -> String {
        let d = c.usingColorSpace(.sRGB) ?? c
        return String(format: "#%02X%02X%02X", Int(round(d.redComponent * 255)), Int(round(d.greenComponent * 255)), Int(round(d.blueComponent * 255)))
    }

    static func isDark(_ appearance: NSAppearance) -> Bool { appearance.bestMatch(from: [.darkAqua, .aqua]) == .darkAqua }
    static var systemIsDark: Bool { isDark(NSApp?.effectiveAppearance ?? .currentDrawing()) }
    private static var asked: Bool?      // the appearance `asking` wants the colours of, whatever the system has

    private static func asking(dark: Bool, _ work: () -> Void) {
        let before = asked
        asked = dark
        NSAppearance(named: dark ? .darkAqua : .aqua)!.performAsCurrentDrawingAppearance(work)
        asked = before
    }

    /// Worked out anew each time it is drawn (measured: AppKit keeps no answer).
    private static func dynamic(_ light: NSColor, _ dark: NSColor) -> NSColor {
        NSColor(name: nil) { _ in asked ?? systemIsDark ? dark : light }
    }

    private static func themed(_ pick: (Theme) -> NSColor?, fallback: NSColor) -> NSColor {
        let light = lightTheme.flatMap(pick), dark = darkTheme.flatMap(pick)
        return (light == nil && dark == nil) ? fallback : dynamic(light ?? dark ?? fallback, dark ?? light ?? fallback)
    }

    fileprivate static var cache: [String: NSColor] = [:]

    /// What colours the role is taken from after the user's `category.<role>` setting.
    static func category(of role: Role) -> String {
        if let c = Settings.store.string(forKey: "category." + role.key), c == "text" || Theme.categoryNames.contains(c) { return c }
        return role.category
    }

    static func color(_ key: String) -> NSColor {
        if let c = cache[key] { return c }
        guard let role = roles.first(where: { $0.key == key }) else { return text }   // a role the table does not define: plain text
        let builtIn = dynamic(parse(role.light)!, parse(role.dark)!)
        var result = themed({ $0.categories[category(of: role)] ?? ($0.text) }, fallback: builtIn)
        if category(of: role) == "text" { result = text }
        if let spec = Settings.store.string(forKey: "color." + key) {
            let parts = spec.split(separator: ",").map(String.init)
            if let first = parts.first.flatMap(parse) { result = dynamic(first, parts.count > 1 ? (parse(parts[1]) ?? first) : first) }
        }
        cache[key] = result
        return result
    }

    // The canvas: plain text, background, caret, selection. With `themeCanvas` = 0, or with no theme, the system's.
    private static var canvas: Bool { Settings.flag("themeCanvas") }
    static var text: NSColor { canvas ? themed({ $0.text }, fallback: .textColor) : .textColor }
    static var background: NSColor { canvas ? themed({ $0.background }, fallback: .textBackgroundColor) : .textBackgroundColor }
    static var insertionPoint: NSColor { canvas ? themed({ $0.insertionPoint }, fallback: .textColor) : .textColor }
    static var selection: NSColor? {
        guard canvas, lightTheme?.selection != nil || darkTheme?.selection != nil else { return nil }
        return themed({ $0.selection }, fallback: .selectedTextBackgroundColor)
    }

    // The marks of what another program changed: `color.outside` and `color.bothChanged` ("#RRGGBB" or "#LIGHT,#DARK") replace the system's.
    private static func own(_ key: String, _ system: NSColor) -> NSColor {
        let parts = ownParts(key)
        return parts.first.map { dynamic($0, parts.last!) } ?? system
    }
    private static func ownParts(_ key: String) -> [NSColor] { (Settings.store.string(forKey: "color." + key) ?? "").split(separator: ",").compactMap { parse(String($0)) } }
    /// The line numbers: `color.lineNumbers` in the same form; nil = the text's colour, as strong as `lineNumberOpacity` says.
    static var lineNumbers: NSColor? { Settings.store.string(forKey: "color.lineNumbers").flatMap { $0.isEmpty ? nil : own("lineNumbers", text) } }
    static var outside: NSColor { own("outside", .controlAccentColor) }
    static var bothChanged: NSColor { own("bothChanged", .systemOrange) }

    /// What lies behind the pages of a PDF, its thumbnails and contents (`color.pdfDesk` in the same form): the system's colour for that. The system's lets a
    /// tenth of what is under it through, so it came out as two greys in different views: here it is laid on the window's colour once, and is one.
    /// It goes by the look of the window it is in, not by the system's as the text's colours do: a PDF has no theme.
    static var desk: NSColor {
        let parts = ownParts("pdfDesk")
        return parts.first.map { light in NSColor(name: nil) { isDark($0) ? parts.last! : light } } ?? systemDesk
    }
    /// The colour of a group of files in the sidebar (`color.fileText` and so on in the same form, else the table's). It goes by the look of the window, as `desk` does.
    static func fileColour(_ key: String) -> NSColor {
        let own = ownParts(key), usual = FileIcons.table?.colours[key]
        guard let light = own.first ?? usual.flatMap({ parse($0.light) }), let dark = own.last ?? usual.flatMap({ parse($0.dark) }) else { return .secondaryLabelColor }
        return NSColor(name: nil) { isDark($0) ? dark : light }
    }
    private static let systemDesk = NSColor(name: nil) { appearance in
        var out = NSColor.underPageBackgroundColor
        appearance.performAsCurrentDrawingAppearance {
            guard let over = NSColor.underPageBackgroundColor.usingColorSpace(.sRGB), let under = NSColor.windowBackgroundColor.usingColorSpace(.sRGB) else { return }
            let a = over.alphaComponent
            func mix(_ o: CGFloat, _ u: CGFloat) -> CGFloat { o * a + u * (1 - a) }
            out = NSColor(srgbRed: mix(over.redComponent, under.redComponent), green: mix(over.greenComponent, under.greenComponent), blue: mix(over.blueComponent, under.blueComponent), alpha: 1)
        }
        return out
    }

    /// Whether the window around the text is dark while the system is light (`dark` = false) or dark: as the theme's canvas is, dark when it is darker than its text.
    /// The same rule as `resolve` in `gui/web/js/colours.js`.
    static func windowIsDark(dark: Bool) -> Bool {
        guard canvas, Settings.flag("themeWindow"), let theme = dark ? darkTheme : lightTheme, let text = theme.text.usingColorSpace(.sRGB),
              let back = theme.background.usingColorSpace(.sRGB) else { return dark }
        func light(_ c: NSColor) -> CGFloat { 0.2126 * c.redComponent + 0.7152 * c.greenComponent + 0.0722 * c.blueComponent }
        return light(back) < light(text)
    }

    /// The appearance of a window that holds the text; nil = the system's.
    static var windowAppearance: NSAppearance? {
        let system = systemIsDark, window = windowIsDark(dark: system)
        return window == system ? nil : NSAppearance(named: window ? .darkAqua : .aqua)
    }

    /// What a window that holds the text is filled with: the theme's canvas, so that sidebar and bar, which let it through, are of one colour with the text; the system's grey when
    /// the theme does not colour the window.
    static var windowBackground: NSColor { canvas && Settings.flag("themeWindow") && lightTheme != nil ? background : .windowBackgroundColor }

    /// These colours for the studio's page (`window.__colophonColours`, in the shape that `gui/web/js/colours.js` makes): both appearances, null = the page's own.
    static func forPage() -> String {
        func look(_ dark: Bool) -> [String: Any] {
            var out: [String: Any] = [:]
            asking(dark: dark) {
                let theme = dark ? darkTheme : lightTheme
                func mine(_ c: NSColor?) -> Any { canvas && theme != nil ? c.map(hex) as Any? ?? NSNull() : NSNull() }
                out = ["roles": Dictionary(uniqueKeysWithValues: roles.map { r in (r.key, category(of: r) == "text" && Settings.store.string(forKey: "color." + r.key) == nil ? mine(text) : hex(color(r.key))) }),
                       "text": mine(theme?.text), "background": mine(theme?.background), "caret": mine(theme?.insertionPoint), "selection": mine(theme?.selection), "numbers": lineNumbers.map(hex) as Any? ?? NSNull(), "dark": windowIsDark(dark: dark)]
            }
            return out
        }
        let files = (FileIcons.table?.colours ?? [:]).mapValues { $0.light }.reduce(into: [String: [String]]()) { $0[$1.key] = [hex(resolved($1.key, dark: false)), hex(resolved($1.key, dark: true))] }
        return (try? JSONSerialization.data(withJSONObject: ["light": look(false), "dark": look(true), "files": files], options: [.sortedKeys])).flatMap { String(data: $0, encoding: .utf8) } ?? "null"
    }

    /// The ground and the text of pandoc's own page beside the text, as the text has them now; empty when the theme does not colour the canvas.
    static func pageStyle() -> String {
        let dark = systemIsDark
        guard canvas, (dark ? darkTheme : lightTheme) != nil else { return "" }
        var css = ""
        asking(dark: dark) { css = ":root { color-scheme: \(windowIsDark(dark: dark) ? "dark" : "light"); background: \(hex(background)); color: \(hex(text)); }\n" }
        return css
    }

    static func listing() -> String {
        var lines = ["theme files found: " + (Theme.available().joined(separator: ", ")),
                     "theme in use: light \(lightTheme?.name ?? "none (built-in soft colours)"), dark \(darkTheme?.name ?? "none (built-in soft colours)")"]
        for r in roles {
            let own = Settings.store.string(forKey: "color." + r.key)
            let cat = category(of: r)
            lines.append("color.\(r.key.padding(toLength: 9, withPad: " ", startingAt: 0)) from \(cat.padding(toLength: 10, withPad: " ", startingAt: 0))" +
                         " built-in \(r.light),\(r.dark)\(own.map { "  (now \($0))" } ?? "")  \(r.help)")
        }
        return lines.joined(separator: "\n")
    }
}
