import Cocoa
import Darwin

/// macOS Finder Services / Quick Actions handler for "Convert with Colophon":
/// receives selected file URLs, picks an editable Studio window (never a read-only
/// protected `.mdz`), uploads only file bytes to `POST /api/outside` with the server's
/// bearer token (plus referenced pictures beside or below Markdown files, refusing links
/// and paths outside the document's folder), and hands the resulting ids to the page
/// (`window.appConvertOutside(ids)`). The page never receives local file paths.
enum ConvertService {
    static let pictureExtensions: Set<String> = [
        "png", "jpg", "jpeg", "gif", "svg", "webp", "bmp", "tif", "tiff", "ico", "avif", "heic",
    ]

    /// Extract regular file URLs from a Finder Services pasteboard.
    static func fileURLs(from pboard: NSPasteboard) -> [URL] {
        let raw = (pboard.readObjects(forClasses: [NSURL.self], options: [.urlReadingFileURLsOnly: true]) as? [URL]) ?? []
        var seen = Set<String>()
        var result: [URL] = []
        for url in raw where url.isFileURL {
            let std = url.standardizedFileURL
            var isDir: ObjCBool = false
            guard FileManager.default.fileExists(atPath: std.path, isDirectory: &isDir), !isDir.boolValue else { continue }
            if seen.insert(std.path).inserted { result.append(std) }
        }
        return result
    }

    /// Read a picture named relative to `folder` without following any symbolic link along the
    /// path or at the leaf, verifying the opened descriptor's real path stays strictly inside `folder`.
    static func openPicture(in folder: URL, relativeName name: String) -> Data? {
        if name.isEmpty || name.contains(":") || name.contains("\\") || name.contains("\0") { return nil }
        let ext = (name as NSString).pathExtension.lowercased()
        guard pictureExtensions.contains(ext) else { return nil }

        let parts = name.split(separator: "/", omittingEmptySubsequences: false).map(String.init)
        guard !parts.isEmpty else { return nil }
        for part in parts {
            if part.isEmpty || part.hasPrefix(".") { return nil }
            if part.trimmingCharacters(in: CharacterSet(charactersIn: " .")) != part { return nil }
        }

        guard let rootReal = realPath(folder.path) else { return nil }
        var walk = URL(fileURLWithPath: rootReal, isDirectory: true)
        for part in parts {
            walk = walk.appendingPathComponent(part, isDirectory: false)
            var st = stat()
            guard lstat(walk.path, &st) == 0 else { return nil }
            if (st.st_mode & S_IFMT) == S_IFLNK { return nil }
        }

        let fd = Darwin.open(walk.path, O_RDONLY | O_NOFOLLOW)
        guard fd >= 0 else { return nil }
        var st = stat()
        guard fstat(fd, &st) == 0, (st.st_mode & S_IFMT) == S_IFREG else {
            Darwin.close(fd)
            return nil
        }
        guard let openedPath = fdRealPath(fd) else {
            Darwin.close(fd)
            return nil
        }
        let expectedPrefix = rootReal.hasSuffix("/") ? rootReal : rootReal + "/"
        guard openedPath.hasPrefix(expectedPrefix) else {
            Darwin.close(fd)
            return nil
        }
        let handle = FileHandle(fileDescriptor: fd, closeOnDealloc: true)
        return try? handle.readToEnd()
    }

    private static func realPath(_ path: String) -> String? {
        var buf = [CChar](repeating: 0, count: Int(PATH_MAX))
        guard Darwin.realpath(path, &buf) != nil else { return nil }
        return String(cString: buf)
    }

    private static func fdRealPath(_ fd: Int32) -> String? {
        var buf = [CChar](repeating: 0, count: Int(PATH_MAX))
        guard fcntl(fd, F_GETPATH, &buf) == 0 else { return nil }
        return String(cString: buf)
    }

    /// Route `urls` to an existing editable Studio window or open a new unsaved Studio window.
    static func open(urls: [URL], serveCommand: String? = nil, done: ((WebStudioController, Bool, [String]) -> Void)? = nil) {
        guard !urls.isEmpty else { return }
        findEditableWindow { existing in
            let target: WebStudioController
            if let existing {
                target = existing
                target.showWindow(nil)
                target.window?.makeKeyAndOrderFront(nil)
            } else {
                target = WebStudioController(serveCommand: serveCommand, unsaved: true)
                target.showWindow(nil)
                target.window?.makeKeyAndOrderFront(nil)
            }
            target.convertOutside(urls: urls) { ok, errors in
                done?(target, ok, errors)
            }
        }
    }

    /// Pick the frontmost open Studio window that can accept outside files (never a protected `.mdz`).
    private static func findEditableWindow(completion: @escaping (WebStudioController?) -> Void) {
        let ordered = orderedStudioWindows()
        func check(_ index: Int) {
            guard index < ordered.count else { completion(nil); return }
            let candidate = ordered[index]
            candidate.canReceiveConversion { editable in
                if editable { completion(candidate) }
                else { check(index + 1) }
            }
        }
        check(0)
    }

    private static func orderedStudioWindows() -> [WebStudioController] {
        let zOrder = NSApp.orderedWindows.compactMap { $0.windowController as? WebStudioController }
        let rest = WebStudioController.all.filter { c in !zOrder.contains(where: { $0 === c }) }
        return zOrder + rest
    }
}

extension WebStudioController {
    /// Whether this Studio window has a live server and is not a protected read-only `.mdz`.
    func canReceiveConversion(_ done: @escaping (Bool) -> Void) {
        guard !closed, failure == nil, ready, let server, let base = server.baseURL, let token = server.token else {
            done(false)
            return
        }
        guard archive != nil else { done(true); return }
        var req = URLRequest(url: base.appendingPathComponent("api/mdz"))
        req.httpMethod = "GET"
        req.setValue("Bearer \(token)", forHTTPHeaderField: "Authorization")
        req.timeoutInterval = 5
        URLSession.shared.dataTask(with: req) { [weak self, weak server] data, resp, _ in
            let ok = (resp as? HTTPURLResponse)?.statusCode == 200
            let json = data.flatMap { try? JSONSerialization.jsonObject(with: $0) as? [String: Any] }
            let isProtected = (json?["protected"] as? Bool) ?? true
            DispatchQueue.main.async {
                guard let self, let server, !self.closed, self.server === server else { done(false); return }
                done(ok && !isProtected)
            }
        }.resume()
    }

    /// Upload `urls` as outside files to this window's server and open Convert on the returned ids.
    func convertOutside(urls: [URL], completion: ((Bool, [String]) -> Void)? = nil) {
        whenReady { [weak self] ok in
            guard let self, ok, !self.closed, let server = self.server, let base = server.baseURL, let token = server.token else {
                completion?(false, ["Colophon Studio did not become ready."])
                return
            }
            let allPDFs = !urls.isEmpty && urls.allSatisfy { $0.pathExtension.lowercased() == "pdf" }
            DispatchQueue.global(qos: .userInitiated).async {
                var ids: [Any] = []
                var errors: [String] = []
                let session = URLSession(configuration: .ephemeral)
                defer { session.invalidateAndCancel() }

                for fileURL in urls {
                    let fileName = fileURL.lastPathComponent
                    guard let data = try? Data(contentsOf: fileURL) else {
                        errors.append("\(fileName): could not read file.")
                        continue
                    }
                    let query = allPDFs
                        ? [URLQueryItem(name: "tray", value: "1"), URLQueryItem(name: "name", value: fileName)]
                        : [URLQueryItem(name: "pictures", value: "1"), URLQueryItem(name: "name", value: fileName)]
                    let (status, answer, netErr) = Self.uploadOutside(session: session, base: base, token: token, query: query, body: data)
                    guard status >= 200 && status < 300, let id = answer?["id"] as? String else {
                        let msg = (answer?["error"] as? String) ?? netErr ?? "HTTP \(status)"
                        errors.append("\(fileName): \(msg)")
                        continue
                    }
                    if allPDFs {
                        ids.append(["upload": id, "name": fileName])
                        continue
                    }
                    ids.append(id)
                    if let wanted = answer?["wanted"] as? [String] {
                        let parent = fileURL.deletingLastPathComponent()
                        for picName in wanted {
                            guard let picData = ConvertService.openPicture(in: parent, relativeName: picName) else { continue }
                            let picQuery = [URLQueryItem(name: "id", value: id), URLQueryItem(name: "name", value: picName)]
                            let (pStatus, pAnswer, _) = Self.uploadOutside(session: session, base: base, token: token, query: picQuery, body: picData)
                            if pStatus < 200 || pStatus >= 300 {
                                if let msg = pAnswer?["error"] as? String { errors.append(msg) }
                                if pStatus == 413 { break }
                            }
                        }
                    }
                }

                let jsonIds = (try? JSONSerialization.data(withJSONObject: ids)).flatMap { String(data: $0, encoding: .utf8) } ?? "[]"
                DispatchQueue.main.async { [weak self, weak server] in
                    guard let self, let server, !self.closed, self.server === server else {
                        completion?(false, errors)
                        return
                    }
                    if !ids.isEmpty {
                        self.web.evaluateJavaScript("window.appConvertOutside && (window.appConvertOutside(\(jsonIds)), 0)", completionHandler: nil)
                    }
                    if !errors.isEmpty {
                        self.say(errors.joined(separator: " / "), stays: false)
                    }
                    completion?(!ids.isEmpty, errors)
                }
            }
        }
    }

    private static func uploadOutside(
        session: URLSession,
        base: URL,
        token: String,
        query: [URLQueryItem],
        body: Data
    ) -> (Int, [String: Any]?, String?) {
        var comps = URLComponents(url: base.appendingPathComponent("api/outside"), resolvingAgainstBaseURL: false)!
        comps.queryItems = query
        var req = URLRequest(url: comps.url!)
        req.httpMethod = "POST"
        req.httpBody = body
        req.setValue("Bearer \(token)", forHTTPHeaderField: "Authorization")
        req.setValue("application/octet-stream", forHTTPHeaderField: "Content-Type")
        req.timeoutInterval = 120
        let sem = DispatchSemaphore(value: 0)
        var status = 0
        var parsed: [String: Any]?
        var netErr: String?
        session.dataTask(with: req) { data, resp, err in
            status = (resp as? HTTPURLResponse)?.statusCode ?? 0
            if let data { parsed = try? JSONSerialization.jsonObject(with: data) as? [String: Any] }
            if let err { netErr = err.localizedDescription }
            sem.signal()
        }.resume()
        _ = sem.wait(timeout: .now() + 125)
        return (status, parsed, netErr)
    }
}
