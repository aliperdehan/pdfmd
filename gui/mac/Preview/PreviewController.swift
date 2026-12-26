import Cocoa
import os
import Quartz
import WebKit

/// Finder's preview at the space bar (Quick Look) for Markdown and YAML: one web view with the page of `gui/web/preview`, which has the switch between the text as it will look and
/// its source. Where the page cannot be shown, the text stands there as it is.
@objc(PreviewController) final class PreviewController: NSViewController, QLPreviewingController, WKNavigationDelegate {
    private let log = Logger(subsystem: PreviewPage.settingsDomain, category: "preview")
    private var done: ((Error?) -> Void)?
    private var file: URL?

    private var folder: URL? { Bundle(for: PreviewController.self).resourceURL?.appendingPathComponent("web") }
    private var settings: UserDefaults? { UserDefaults(suiteName: PreviewPage.settingsDomain) }

    override func loadView() {
        let size = PreviewPage.size(folder: folder, settings: settings)
        view = NSView(frame: NSRect(origin: .zero, size: size)); preferredContentSize = size
    }

    func preparePreviewOfFile(at url: URL, completionHandler: @escaping (Error?) -> Void) {
        done = completionHandler; file = url
        view.subviews.forEach { $0.removeFromSuperview() }
        do {
            guard let folder else { throw CocoaError(.fileNoSuchFile) }
            let web = try PreviewPage.view(for: url, folder: folder, settings: settings, frame: view.bounds, delegate: self)
            view.addSubview(web)
        } catch { plain(because: error) }
    }

    private func finish(_ error: Error? = nil) { done?(error); done = nil }

    private func plain(because reason: Error?) {
        log.error("the page is not shown: \(String(describing: reason), privacy: .public)")
        guard let file, let read = try? PreviewPage.text(of: file, most: 2_000_000) else { return finish(reason) }
        view.subviews.forEach { $0.removeFromSuperview() }
        let scroll = NSTextView.scrollableTextView(); scroll.frame = view.bounds; scroll.autoresizingMask = [.width, .height]
        if let text = scroll.documentView as? NSTextView { text.isEditable = false; text.textContainerInset = NSSize(width: 14, height: 14); text.font = .monospacedSystemFont(ofSize: 12, weight: .regular); text.string = read.text }
        view.addSubview(scroll); finish()
    }

    func webView(_ webView: WKWebView, didFinish navigation: WKNavigation!) {
        webView.evaluateJavaScript("window.PreviewPage ? JSON.stringify(PreviewPage.state()) : ''") { [weak self] answer, error in
            guard let said = answer as? String, !said.isEmpty else { self?.plain(because: error); return }
            self?.log.notice("shown \(said, privacy: .public)"); self?.finish()
        }
    }
    func webView(_ webView: WKWebView, didFailProvisionalNavigation navigation: WKNavigation!, withError error: Error) { plain(because: error) }
    func webView(_ webView: WKWebView, didFail navigation: WKNavigation!, withError error: Error) { plain(because: error) }
    func webViewWebContentProcessDidTerminate(_ webView: WKWebView) { plain(because: nil) }
    func webView(_ webView: WKWebView, decidePolicyFor action: WKNavigationAction, decisionHandler: @escaping (WKNavigationActionPolicy) -> Void) {
        decisionHandler(action.navigationType == .other && action.request.url?.isFileURL == true ? .allow : .cancel)      // the page itself, and nothing after it
    }
}
