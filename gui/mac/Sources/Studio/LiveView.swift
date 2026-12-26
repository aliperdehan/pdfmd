import Cocoa
import WebKit

/// The live view beside a text: the studio's page in its result form (`#result`, gui/web/js/app.js), from the folder's `pdfmd --serve` that the sidebar uses too. The window hands over
/// the text, the selection and the first line on the screen; the page tells which lines are under the pointer, which line was double-clicked and which file a link names. So the
/// view and the rule for matching lines exist once, and what is seen is what pdfmd makes, its own blocks included.
final class LiveView: NSView, WKNavigationDelegate, WKScriptMessageHandler {
    let folder: URL
    let web: WKWebView
    private let server: FolderServer
    private var watch: [NSObjectProtocol] = []
    private var page: URL?                  // the address the page was loaded from; a server that was started again has another one
    private(set) var ready = false
    private var path = "", text = "", sent = 0
    private var selection = NSRange(location: 0, length: 0), line: Int?
    /// For the self-test: how often the page has drawn a text.
    private(set) var drawings = 0

    /// The ranges of the text under the pointer, a line to go to, a file of the folder to open, a finished drawing (seconds, what the page has to say), no server.
    var onMarks: (([NSRange]) -> Void)?
    var onLine: ((Int) -> Void)?
    var onOpen: ((String) -> Void)?
    /// The view was scrolled: the place at its top, a line with a fraction, nil at the end.
    var onScroll: ((Double?) -> Void)?
    var onDrawn: ((Double, String) -> Void)?
    var onFailure: ((String) -> Void)?

    init(folder: URL) {
        self.folder = folder
        server = FolderServer.of(folder)
        let config = WKWebViewConfiguration()
        config.websiteDataStore = .nonPersistent()
        config.userContentController.addUserScript(WKUserScript(source: "window.__colophonColours = \(Palette.forPage())", injectionTime: .atDocumentStart, forMainFrameOnly: true))
        web = WKWebView(frame: .zero, configuration: config)
        super.init(frame: .zero)
        config.userContentController.add(WeakHandler(self), name: "colophon")
        web.navigationDelegate = self
        web.alphaValue = 0                   // until there is something to see: an empty page of another colour would flash
        web.underPageBackgroundColor = Palette.windowBackground
        web.autoresizingMask = [.width, .height]
        addSubview(web)
        followSystem()
        watch.append(NotificationCenter.default.addObserver(forName: FolderServer.changed, object: server, queue: .main) { [weak self] _ in self?.serverChanged() })
        watch.append(NotificationCenter.default.addObserver(forName: Settings.changed, object: nil, queue: .main) { [weak self] _ in
            self?.followSystem()
            self?.web.evaluateJavaScript("window.appColours && (window.appColours(\(Palette.forPage())), 0)", completionHandler: nil)
        })
        server.join(self)
        serverChanged()
    }

    required init?(coder: NSCoder) { fatalError("not used") }

    /// The page goes by the system's appearance, as the text's colours do, whatever the frame around it has (as in the studio's window).
    private func followSystem() { web.appearance = Palette.windowAppearance == nil ? nil : NSApplication.shared.effectiveAppearance }

    /// The view goes: its share in the server too.
    func close() {
        watch.forEach(NotificationCenter.default.removeObserver)
        watch = []
        web.stopLoading()
        web.configuration.userContentController.removeScriptMessageHandler(forName: "colophon")
        server.leave(self)
        onMarks = nil; onLine = nil; onScroll = nil; onOpen = nil; onDrawn = nil; onFailure = nil
    }

    private func serverChanged() {
        switch server.state {
        case .ready:
            guard let base = server.page, base != page, var address = URLComponents(url: base, resolvingAgainstBaseURL: false) else { return }
            page = base; ready = false
            address.fragment = "result"
            if let url = address.url { web.load(URLRequest(url: url)) }
        case .failed(let why): ready = false; page = nil; onFailure?(why)
        case .idle, .starting: break
        }
    }

    // MARK: what the window says

    func show(_ text: String, path: String) {
        (self.text, self.path) = (text, path)
        sent += 1
        guard ready else { return }
        call("appResult.text(path, text)", ["path": path, "text": text])
    }
    func select(_ range: NSRange) {
        selection = range
        if ready { call("appResult.select(from, to)", ["from": range.location, "to": NSMaxRange(range)]) }
    }
    /// The line at the top of the text's window.
    func follow(_ line: Int?) {
        self.line = line
        if ready, let line { call("appResult.line(n)", ["n": line]) }
    }
    private func call(_ code: String, _ values: [String: Any]) { web.callAsyncJavaScript("window." + code, arguments: values, in: nil, in: .page, completionHandler: nil) }

    // MARK: what the page says

    func userContentController(_ controller: WKUserContentController, didReceive message: WKScriptMessage) {
        guard message.frameInfo.isMainFrame, let said = message.body as? [String: Any], let type = said["type"] as? String else { return }
        switch type {
        case "ready":
            ready = true
            show(text, path: path); follow(line); select(selection)
        case "drawn":
            guard said["path"] as? String == path else { return }
            drawings += 1
            web.alphaValue = 1
            onDrawn?((said["seconds"] as? NSNumber)?.doubleValue ?? 0, said["problem"] as? String ?? "")
        case "marks":
            let length = (text as NSString).length
            onMarks?((said["marks"] as? [[String: Any]] ?? []).compactMap { m in
                guard let from = (m["from"] as? NSNumber)?.intValue, let to = (m["to"] as? NSNumber)?.intValue, from >= 0, to >= from, to <= length else { return nil }
                return NSRange(location: from, length: to - from)
            })
        case "line": if let n = (said["line"] as? NSNumber)?.intValue, n > 0 { onLine?(n) }
        case "top": if let n = (said["line"] as? NSNumber)?.doubleValue { onScroll?(n > 0 ? n : nil) }
        case "open": if let name = said["path"] as? String { onOpen?(name) }
        default: break
        }
    }

    // MARK: nothing but this page is ever loaded here

    func webView(_ webView: WKWebView, decidePolicyFor action: WKNavigationAction, decisionHandler: @escaping (WKNavigationActionPolicy) -> Void) {
        guard let url = action.request.url, let page else { decisionHandler(.cancel); return }
        let own = url.scheme == page.scheme && url.host == page.host && url.port == page.port
        if action.navigationType == .linkActivated {         // the page keeps its own links to itself; what gets here leads outside
            if !own, ["http", "https", "mailto"].contains(url.scheme?.lowercased() ?? "") { NSWorkspace.shared.open(url) }
            decisionHandler(.cancel); return
        }
        decisionHandler(own ? .allow : .cancel)
    }
    func webViewWebContentProcessDidTerminate(_ webView: WKWebView) { page = nil; ready = false; serverChanged() }
}
