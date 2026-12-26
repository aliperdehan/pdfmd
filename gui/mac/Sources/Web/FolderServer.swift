import Foundation

/// `pdfmd --serve` for one folder, shared by the editor windows that show it: started when the first of them asks, stopped when the last one goes. It
/// answers with pdfmd's own JSON; the app reads no folder by itself. Without pdfmd it says so and the window stays a plain editor.
final class FolderServer {
    struct File: Equatable { let name: String; let kind: String }           // the path in the folder; markdown, bib, csv, pdf, image ... or other
    struct Project: Equatable {
        var name = "", main: String?, files: [File] = [], limit: Int?        // `limit`: only the first so many are listed
    }
    enum State: Equatable { case idle, starting, ready, failed(String) }

    /// Posted (on the main thread) when `state` or `project` is another one; the object is the server.
    static let changed = Notification.Name("FolderServerChanged")
    /// For the self-test: this command instead of the pdfmd that is found.
    static var commandOverride: String?
    private static var all: [String: FolderServer] = [:]

    let folder: URL
    private(set) var state = State.idle
    private(set) var project = Project()
    /// Folders of the sidebar that were opened (true) or closed (false) by hand, for every window of this folder.
    var opened: [String: Bool] = [:]
    /// For the self-test: how often the list was asked for.
    private(set) var listings = 0
    private var users = Set<ObjectIdentifier>()
    private var server: StudioServer?
    private var base: URL?, token = ""
    private var watcher: DiskWatcher?
    private var asking = false, again = false
    /// The address of the page, with the token, while the server runs.
    var page: URL? { state == .ready ? base : nil }
    private let session = URLSession(configuration: .ephemeral)

    private init(folder: URL) { self.folder = folder }

    static func key(_ folder: URL) -> String { folder.resolvingSymlinksInPath().standardizedFileURL.path }
    static func of(_ folder: URL) -> FolderServer {
        if let known = all[key(folder)] { return known }
        let new = FolderServer(folder: folder)
        all[key(folder)] = new
        return new
    }
    static var running: Int { all.values.filter { $0.server != nil }.count }
    static func stopAll() { for s in all.values { s.server?.stop() } }

    func join(_ user: AnyObject) {
        users.insert(ObjectIdentifier(user))
        if watcher == nil { watcher = DiskWatcher(url: folder) { [weak self] in self?.refresh() } }     // a file was added or taken away beside the document
        refresh()
    }

    func leave(_ user: AnyObject) {
        guard users.remove(ObjectIdentifier(user)) != nil, users.isEmpty else { return }
        watcher?.stop(); watcher = nil
        server?.stop(); server = nil
        base = nil
        state = .idle
        FolderServer.all[FolderServer.key(folder)] = nil
    }

    private func turn(_ new: State) {
        guard state != new else { return }
        state = new
        NotificationCenter.default.post(name: FolderServer.changed, object: self)
    }

    /// Asks for the list of files again; starts the server when it does not run (also after a failure: this is "Try Again").
    func refresh() {
        guard !users.isEmpty else { return }
        switch state {
        case .starting: again = true
        case .ready: list()
        case .idle, .failed: start()
        }
    }

    private func start() {
        turn(.starting)
        let s = StudioServer(folder: folder)
        server = s
        s.start(commandOverride: FolderServer.commandOverride, exited: { [weak self] status in
            guard let self, self.server === s else { return }
            self.server = nil; self.base = nil
            self.turn(.failed("pdfmd's server stopped (status \(status))."))
        }, done: { [weak self] result in
            guard let self, self.server === s else { return }
            switch result {
            case .success(let url):
                self.base = url
                self.token = URLComponents(url: url, resolvingAgainstBaseURL: false)?.queryItems?.first { $0.name == "t" }?.value ?? ""
                self.list()
            case .failure(let failure):
                self.server = nil
                self.turn(.failed(failure.message))
            }
        })
    }

    private func list() {
        if asking { again = true; return }
        asking = true; again = false
        ask("/api/project") { [weak self] answer, why in
            guard let self else { return }
            self.asking = false
            guard self.server != nil else { return }
            guard let answer else { self.turn(.failed(why ?? "pdfmd's server gave no answer.")); return }
            self.listings += 1
            var new = Project(name: answer["name"] as? String ?? self.folder.lastPathComponent, main: answer["main"] as? String, limit: answer["treeTruncated"] as? Int)
            new.files = (answer["tree"] as? [[String: Any]] ?? []).compactMap { f in (f["name"] as? String).map { File(name: $0, kind: f["kind"] as? String ?? "other") } }
            let same = new == self.project && self.state == .ready
            self.project = new
            self.state = .ready
            if !same { NotificationCenter.default.post(name: FolderServer.changed, object: self) }
            if self.again { self.list() }
        }
    }

    /// One question to the server; `done` runs on the main thread with the JSON object, or with why there is none.
    func ask(_ path: String, body: [String: Any]? = nil, done: @escaping ([String: Any]?, String?) -> Void) {
        guard let base, let url = URL(string: path, relativeTo: base) else { done(nil, nil); return }
        var request = URLRequest(url: url)
        request.setValue("Bearer " + token, forHTTPHeaderField: "Authorization")
        if let body {
            request.httpMethod = "POST"
            request.setValue("application/json", forHTTPHeaderField: "Content-Type")
            request.httpBody = try? JSONSerialization.data(withJSONObject: body)
        }
        let limit = Settings.number("studioServerTimeout")
        if limit > 0 { request.timeoutInterval = limit }
        session.dataTask(with: request) { data, _, error in
            let object = data.flatMap { try? JSONSerialization.jsonObject(with: $0) } as? [String: Any]
            DispatchQueue.main.async {
                if let said = object?["error"] as? String { done(nil, said) } else { done(object, error?.localizedDescription) }
            }
        }.resume()
    }
}
