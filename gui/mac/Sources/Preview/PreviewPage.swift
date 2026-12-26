import Cocoa
import WebKit

/// The page of the preview at the space bar (`gui/web/preview`) with a file in it. Compiled into the app, for `--smoke-preview`, and into the extension that Finder asks
/// (`Preview/PreviewController.swift`, built by `preview.sh`); so it uses nothing else of the app.
/// The extension lives in a sandbox: it reads the file it is given, its own bundle, Colophon's settings and the folders with the person's themes, and no more.
enum PreviewPage {
    static let settingsDomain = "io.github.aliperdehan.pdfmdedit"

    /// `folder` is a copy of `gui/web`, or the part of it that the extension carries (preview, syntax, themes, js/colours.js).
    static func script(for file: URL, folder: URL, settings: UserDefaults?) throws -> String {
        func json(_ path: String) throws -> Any { try JSONSerialization.jsonObject(with: Data(contentsOf: folder.appendingPathComponent(path))) }
        let defaults = try json("preview/defaults.json") as? [String: String] ?? [:], table = try json("syntax/syntaxes.json")
        let roles = ((table as? [String: Any])?["roles"] as? [[String: Any]] ?? []).compactMap { $0["key"] as? String }
        var own: [String: String] = [:]
        for key in Array(defaults.keys) + roles.flatMap({ ["color.\($0)", "category.\($0)"] }) {
            if let v = settings?.object(forKey: key) { own[key] = (v as? NSNumber)?.stringValue ?? v as? String }
        }
        var themes: [String: Any] = [:]
        for key in ["theme", "themeDark"] { if let name = own[key] ?? defaults[key], !name.isEmpty, let t = theme(name, folder) { themes[name] = t } }
        let least = 1.0, most = max(least, Double(own["previewMaxKB"] ?? "") ?? Double(defaults["previewMaxKB"] ?? "") ?? least) * 1024
        let read = try text(of: file, most: Int(min(most, Double(Int32.max))))
        let data = try JSONSerialization.data(withJSONObject: ["name": file.lastPathComponent, "text": read.text, "cut": read.cut, "table": table, "themes": themes, "defaults": defaults, "settings": own] as [String: Any])
        return "window.PREVIEW = " + String(decoding: data, as: UTF8.self) + ";"
    }

    /// How large a window the preview asks for: Finder keeps it to the screen.
    static func size(folder: URL?, settings: UserDefaults?) -> NSSize {
        let defaults = folder.flatMap { try? Data(contentsOf: $0.appendingPathComponent("preview/defaults.json")) }.flatMap { try? JSONSerialization.jsonObject(with: $0) as? [String: String] } ?? [:]
        func side(_ key: String) -> CGFloat? {
            let own = settings?.object(forKey: key).flatMap { ($0 as? NSNumber)?.doubleValue ?? Double("\($0)") }
            return [own, Double(defaults[key] ?? "")].compactMap { $0 }.first { $0.isFinite && $0 > 0 }.map { CGFloat($0) }
        }
        return NSSize(width: side("previewWindowWidth") ?? 800, height: side("previewWindowHeight") ?? 700)      // the numbers here only where the page is missing too
    }

    private static func theme(_ name: String, _ folder: URL) -> Any? {
        guard !name.contains("/") else { return nil }
        // the real home: in the sandbox NSHomeDirectory() is the extension's own folder
        let home = URL(fileURLWithPath: getpwuid(getuid()).map { String(cString: $0.pointee.pw_dir) } ?? NSHomeDirectory()), support = home.appendingPathComponent("Library/Application Support")
        for place in [support.appendingPathComponent("pdfmdedit/Themes"), support.appendingPathComponent("CotEditor/Themes"), folder.appendingPathComponent("themes")] {
            if let d = try? Data(contentsOf: place.appendingPathComponent(name + ".cottheme")), let t = try? JSONSerialization.jsonObject(with: d) { return t }
        }
        return nil
    }

    /// The beginning of a file, in whatever encoding it is.
    static func text(of file: URL, most: Int) throws -> (text: String, cut: Bool) {
        let handle = try FileHandle(forReadingFrom: file); defer { try? handle.close() }
        var data = try handle.read(upToCount: most + 1) ?? Data()
        let cut = data.count > most
        if cut { data = data.prefix(data.lastIndex(of: 10).map { $0 + 1 } ?? most) }      // whole lines
        if let s = String(data: data, encoding: .utf8) { return (s, cut) }
        var found: NSString?
        let encoding = NSString.stringEncoding(for: data, encodingOptions: [.allowLossyKey: false], convertedString: &found, usedLossyConversion: nil)
        return (encoding != 0 ? found as String? ?? "" : String(decoding: data, as: UTF8.self), cut)
    }

    /// A web view that shows the file; the document's links lead nowhere, and nothing is stored.
    static func view(for file: URL, folder: URL, settings: UserDefaults?, frame: NSRect, delegate: WKNavigationDelegate) throws -> WKWebView {
        let configuration = WKWebViewConfiguration()
        configuration.websiteDataStore = .nonPersistent()
        configuration.userContentController.addUserScript(WKUserScript(source: try script(for: file, folder: folder, settings: settings), injectionTime: .atDocumentStart, forMainFrameOnly: true))
        let web = WKWebView(frame: frame, configuration: configuration)
        web.autoresizingMask = [.width, .height]
        web.navigationDelegate = delegate
        web.loadFileURL(folder.appendingPathComponent("preview/index.html"), allowingReadAccessTo: folder)
        return web
    }
}
