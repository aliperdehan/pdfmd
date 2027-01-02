import Cocoa

/// `pdfmdedit --smoke-convert`: verifies macOS "Convert with Colophon" (`NSServices`),
/// symlink-safe relative picture containment (`ConvertService.openPicture`), pasteboard
/// file extraction, and `StudioServer.announced` token extraction without opening a window.
enum ConvertSmoke {
    static func run() {
        NSApplication.shared.setActivationPolicy(.accessory)
        var failed = 0
        func check(_ name: String, _ ok: Bool, _ detail: String = "") {
            print((ok ? "OK   " : "FAIL ") + name + (ok || detail.isEmpty ? "" : " (\(detail))"))
            if !ok { failed += 1 }
        }

        // 1. StudioServer.announced extracts url, origin and bearer token
        let line = #"{"api": 1, "url": "http://127.0.0.1:41234/?t=secret-tok", "token": "secret-tok", "root": "/tmp"}"#
        let parsed = StudioServer.announced(in: line)
        check("announced extracts token from JSON", parsed?.token == "secret-tok", "\(parsed?.token ?? "nil")")
        let fallback = StudioServer.announced(in: #"{"url": "http://127.0.0.1:41234/?t=from-url"}"#)
        check("announced falls back to URL query token", fallback?.token == "from-url", "\(fallback?.token ?? "nil")")
        check("origin strips query and path", parsed.flatMap { StudioServer.origin(of: $0.url)?.absoluteString } == "http://127.0.0.1:41234", "")

        // 2. ConvertService.openPicture enforces strict containment and rejects symlinks
        let fm = FileManager.default
        let root = URL(fileURLWithPath: NSTemporaryDirectory()).appendingPathComponent("colophon-convert-smoke-\(getpid())")
        let outside = URL(fileURLWithPath: NSTemporaryDirectory()).appendingPathComponent("colophon-convert-outside-\(getpid())")
        defer {
            try? fm.removeItem(at: root)
            try? fm.removeItem(at: outside)
        }
        try? fm.createDirectory(at: root.appendingPathComponent("parts, & more"), withIntermediateDirectories: true)
        try? fm.createDirectory(at: root.appendingPathComponent(".hidden"), withIntermediateDirectories: true)
        try? fm.createDirectory(at: outside, withIntermediateDirectories: true)

        let pngBytes = Data([0x89, 0x50, 0x4E, 0x47, 0x0D, 0x0A, 0x1A, 0x0A])
        try? pngBytes.write(to: root.appendingPathComponent("beside.png"))
        try? pngBytes.write(to: root.appendingPathComponent("parts, & more/picture.png"))
        try? pngBytes.write(to: root.appendingPathComponent(".hidden/secret.png"))
        try? Data("not a picture".utf8).write(to: root.appendingPathComponent("notes.txt"))
        try? pngBytes.write(to: outside.appendingPathComponent("escape.png"))
        try? fm.createSymbolicLink(at: root.appendingPathComponent("link.png"), withDestinationURL: outside.appendingPathComponent("escape.png"))
        try? fm.createSymbolicLink(at: root.appendingPathComponent("linkdir"), withDestinationURL: outside)

        check("reads picture beside the Markdown file", ConvertService.openPicture(in: root, relativeName: "beside.png") == pngBytes)
        check("reads picture in nested folder with punctuation", ConvertService.openPicture(in: root, relativeName: "parts, & more/picture.png") == pngBytes)
        for bad in [
            "../colophon-convert-outside-\(getpid())/escape.png",
            "parts, & more/../beside.png",
            "/etc/hosts",
            ".hidden/secret.png",
            "notes.txt",
            "link.png",
            "linkdir/escape.png",
            "sub\\beside.png",
            "C:beside.png",
            "missing.png",
        ] {
            check("refuses \(bad)", ConvertService.openPicture(in: root, relativeName: bad) == nil)
        }

        // 3. Pasteboard extraction keeps regular files and ignores folders and duplicates
        let pb = NSPasteboard.withUniqueName()
        let fileA = root.appendingPathComponent("beside.png")
        pb.writeObjects([fileA as NSURL, root as NSURL, fileA as NSURL])
        let extracted = ConvertService.fileURLs(from: pb)
        check("pasteboard keeps unique regular files only", extracted.map(\.lastPathComponent) == ["beside.png"], "\(extracted)")

        // 4. App bundle Info.plist declares NSServices "Convert with Colophon" when run from .app
        if let services = Bundle.main.object(forInfoDictionaryKey: "NSServices") as? [[String: Any]] {
            let hit = services.first { ($0["NSMessage"] as? String) == "convertWithColophon" }
            let title = (hit?["NSMenuItem"] as? [String: String])?["default"]
            check("Info.plist NSServices declares Convert with Colophon", title == "Convert with Colophon", "\(title ?? "nil")")
        }

        if failed > 0 {
            print("\(failed) check(s) failed")
            exit(1)
        }
        print("all ConvertService checks passed")
    }
}
