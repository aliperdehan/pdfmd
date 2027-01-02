import Cocoa

let args = Array(CommandLine.arguments.dropFirst())
/// The folder that a check made for a real pdfmd's settings and caches; removed when the check ends.
var checkFolder: UnsafeMutablePointer<CChar>?

// `colophon VERB ...` (started by the colophon script): no window, no application object
if CLI.isCommandLine(args) { CLI.run(args) }

if args.contains("--version") { print("Colophon \(appVersion)"); exit(0) }
// In-process checks must be isolated before any window or argument override reads its settings.
if args.contains(where: { $0.hasPrefix("--smoke") || ["--bench", "--bench-pdf", "--live-pdf", "--live-studio", "--pop-screenshot", "--web-screenshot", "--web_screenshot"].contains($0) }) {
    setlinebuf(stdout)
    Settings.checking = true
    Settings.store = CheckDefaults()
    PdfmdTool.persistDiscovery = false
    // A real pdfmd that a check starts writes its build records and caches, and reads its settings: not the person's own ones.
    let own = URL(fileURLWithPath: NSTemporaryDirectory()).appendingPathComponent("colophon-check-\(getpid())")
    for name in ["XDG_CONFIG_HOME", "XDG_CACHE_HOME", "XDG_DATA_HOME"] {
        let folder = own.appendingPathComponent(name.lowercased())
        try? FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
        setenv(name, folder.path, 1)
    }
    checkFolder = strdup(own.path)
    atexit { checkFolder.map { try? FileManager.default.removeItem(atPath: String(cString: $0)) } }
}
// macOS makes ". " of two spaces when the person's keyboard settings say so. In Markdown two spaces at the end of a line are a line break, and in code they are two spaces.
do {
    var domain = UserDefaults.standard.volatileDomain(forName: UserDefaults.argumentDomain)     // lasts for this run and wins over the system's; NSTextView has no property for it
    domain["NSAutomaticPeriodSubstitutionEnabled"] = false
    UserDefaults.standard.setVolatileDomain(domain, forName: UserDefaults.argumentDomain)
}
// `--set key=value` overrides a setting for this run (benchmark and smoke test).
for (i, a) in args.enumerated() where a == "--set" && i + 1 < args.count {
    let kv = args[i + 1].split(separator: "=", maxSplits: 1).map(String.init)
    // the argument domain: lasts for this run only (UserDefaults.set wrote into the app's real settings for good)
    if kv.count == 2 {
        var domain = Settings.store.volatileDomain(forName: UserDefaults.argumentDomain)
        domain[kv[0]] = Double(kv[1]) ?? kv[1]
        Settings.store.setVolatileDomain(domain, forName: UserDefaults.argumentDomain)
    }
}

if args.contains("--fonts") { print(monospacedFamilies().joined(separator: "\n")); exit(0) }
if let i = args.firstIndex(of: "--menus") {   // the menu bar as text, one line an item: title, key, action, tag; for one kind of window (text, pdf, html, picture, studio) or, without, all of it
    _ = NSApplication.shared
    let app = AppDelegate(), kinds = i + 1 < args.count ? [args[i + 1]] : ["text", "pdf", "html", "picture", "studio"]
    app.buildMenus()
    func walk(_ m: NSMenu, _ depth: Int) {
        for i in m.items where !i.isHidden {
            let key = i.keyEquivalent.unicodeScalars.map { $0.value < 33 || $0.value > 126 ? String(format: "U+%04X", $0.value) : String($0) }.joined()
            print(String(repeating: "  ", count: depth) + (i.isSeparatorItem ? "-" : [depth == 0 ? i.submenu?.title ?? "" : i.title, key.isEmpty ? "" : "\(i.keyEquivalentModifierMask.rawValue >> 17) \(key)",
                                                                                     i.action.map(NSStringFromSelector) ?? "", i.tag == 0 ? "" : String(i.tag)].joined(separator: " | ")))
            if let sub = i.submenu { walk(sub, depth + 1) }
        }
    }
    for kind in kinds { app.showCommands(for: kind); if kinds.count > 1 { print("== \(kind)") }; walk(NSApp.mainMenu!, 0) }
    exit(0)
}
if args.contains("--themes") { print(Theme.available().joined(separator: "\n")); exit(0) }
if args.contains("--settings") { print(Settings.listing()); print("font in use: \(editorFont().fontName) \(editorFont().pointSize) pt"); print(); print(Palette.listing()); exit(0) }

// `--gen MB PATH` writes the benchmark's generated document, to open it by hand.
if let i = args.firstIndex(of: "--gen"), i + 2 < args.count {
    try! Bench.generate(mb: Double(args[i + 1]) ?? 10).write(toFile: args[i + 2], atomically: true, encoding: .utf8)
    exit(0)
}

private final class CheckDefaults: UserDefaults {
    private let lock = NSLock()
    private var values: [String: Any] = [:]

    override func object(forKey key: String) -> Any? {
        lock.lock(); defer { lock.unlock() }
        return volatileDomain(forName: UserDefaults.argumentDomain)[key] ?? values[key]
    }

    override func string(forKey key: String) -> String? { object(forKey: key) as? String }

    override func set(_ value: Any?, forKey key: String) {
        lock.lock(); defer { lock.unlock() }
        values[key] = value
    }

    override func removeObject(forKey key: String) { set(nil, forKey: key) }
    override func set(_ value: Int, forKey key: String) { set(value as Any, forKey: key) }
    override func set(_ value: Double, forKey key: String) { set(value as Any, forKey: key) }
    override func set(_ value: Float, forKey key: String) { set(value as Any, forKey: key) }
    override func set(_ value: Bool, forKey key: String) { set(value as Any, forKey: key) }
}

let app = NSApplication.shared
_ = DocController()

if args.contains("--bench") { Bench.run(args); exit(0) }
if let i = args.firstIndex(of: "--smoke"), i + 1 < args.count { Smoke.run(args[i + 1]); exit(0) }
if let i = args.firstIndex(of: "--smoke-prefs"), i + 1 < args.count { PrefsSmoke.run(args[i + 1]); exit(0) }
if let i = args.firstIndex(of: "--smoke-pdf"), i + 1 < args.count { PDFSmoke.run(args[i + 1]); exit(0) }
if let i = args.firstIndex(of: "--smoke-build"), i + 1 < args.count { BuildSmoke.run(args[i + 1], real: args.contains("--real")); exit(0) }
if let i = args.firstIndex(of: "--smoke-keys"), i + 1 < args.count { Smoke.keys(args[i + 1]); exit(0) }
if let i = args.firstIndex(of: "--smoke-find"), i + 1 < args.count { FindSmoke.run(args[i + 1], i + 2 < args.count && !args[i + 2].hasPrefix("-") ? args[i + 2] : nil) }
if let i = args.firstIndex(of: "--smoke-insert"), i + 1 < args.count { InsertSmoke.run(args[i + 1]) }
if let i = args.firstIndex(of: "--smoke-sidebar"), i + 1 < args.count { SidebarSmoke.run(args[i + 1]) }
if let i = args.firstIndex(of: "--smoke-merge"), i + 1 < args.count { MergeSmoke.run(args[i + 1]) }
if args.contains("--smoke-outside") { OutsideSmoke.run() }
if let i = args.firstIndex(of: "--smoke-live"), i + 1 < args.count { LiveSmoke.run(args[i + 1]) }
if args.contains("--smoke-cli") { CLISmoke.run(); exit(0) }
if args.contains("--smoke-unsaved") { UnsavedSmoke.run() }
if let i = args.firstIndex(of: "--smoke-mdz"), i + 1 < args.count { ArchiveSmoke.run(args[i + 1]) }
if args.contains("--smoke-export") { ExportSmoke.run(); exit(0) }
if args.contains("--smoke-studio") { StudioSmoke.run(); exit(0) }
if args.contains("--smoke-html") { HTMLSmoke.run(); exit(0) }
if args.contains("--smoke-picture") { PictureSmoke.run(); exit(0) }
if args.contains("--smoke-preview") { PreviewSmoke.run(args) }
if args.contains("--smoke-web") { WebSmoke.run(); exit(0) }
if args.contains("--smoke-convert") { ConvertSmoke.run(); exit(0) }
if args.contains("--smoke-syntax") { SyntaxSmoke.run() }
if args.contains("--web-screenshot") { WebSmoke.screenshot(args); exit(0) }
if args.contains("--smoke-pop") { PopSmoke.run(); exit(0) }
if args.contains("--smoke-untitled") { Smoke.untitled() }
if args.contains("--smoke-tabs") { Smoke.tabs() }
if args.contains("--smoke-typing") { TypingSmoke.run() }
if let i = args.firstIndex(of: "--pop-screenshot"), i + 1 < args.count { PopSmoke.screenshot(args); exit(0) }
if let i = args.firstIndex(of: "--bench-pdf"), i + 1 < args.count { PDFSmoke.bench(args[i + 1]); exit(0) }
if args.contains("--live-pdf") { PDFLive.run(args) }
if args.contains("--live-studio") { StudioLive.run(args) }
if let i = args.firstIndex(of: "--smoke-save"), i + 1 < args.count { Smoke.save(args[i + 1]); exit(0) }
// A check without the file it needs, or one that does not exist: never the app itself, on the person's screen.
if let check = args.first(where: { $0.hasPrefix("--smoke") || $0.hasPrefix("--bench") }) {
    fputs("colophon: \(check) is no check, or it needs a file (gui/mac/README.md lists them)\n", stderr)
    exit(2)
}

let delegate = AppDelegate()
app.delegate = delegate
app.setActivationPolicy(.regular)
app.run()
