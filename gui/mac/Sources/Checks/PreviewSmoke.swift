import Cocoa
import WebKit

/// `pdfmdedit --smoke-preview [FILE --png DIR]`: the preview at the space bar, without Finder and without a window on the screen: the extension stands in the app and is signed, its defaults are
/// the settings' own, and its page, in the web view the extension uses, shows Markdown and its source, YAML, a file that is cut short and one in another encoding, and lets nothing in a document run.
/// With FILE it only draws that file, both views in light and dark, into pictures.
enum PreviewSmoke {
    private final class Waiter: NSObject, WKNavigationDelegate {
        var done = false, problem: Error?
        func webView(_ webView: WKWebView, didFinish navigation: WKNavigation!) { done = true }
        func webView(_ webView: WKWebView, didFail navigation: WKNavigation!, withError error: Error) { problem = error; done = true }
        func webView(_ webView: WKWebView, didFailProvisionalNavigation navigation: WKNavigation!, withError error: Error) { problem = error; done = true }
    }
    private static var failed = 0
    private static func check(_ name: String, _ ok: Bool, _ detail: String = "") { print("\(ok ? "ok  " : "FAIL") \(name)\(ok || detail.isEmpty ? "" : ": \(detail)")"); if !ok { failed += 1 } }

    private static func js(_ web: WKWebView, _ code: String) -> String {
        var value = "", done = false
        web.evaluateJavaScript(code) { r, e in value = r.map { "\($0)" } ?? "error \(String(describing: e))"; done = true }
        _ = PDFSmoke.wait(10) { done }
        return value
    }

    private static func open(_ file: URL, _ folder: URL, _ settings: UserDefaults, dark: Bool = false) -> (NSWindow, WKWebView)? {
        let waiter = Waiter(), window = NSWindow(contentRect: NSRect(x: 0, y: 0, width: 800, height: 700), styleMask: [.borderless], backing: .buffered, defer: true)
        window.isReleasedWhenClosed = false; window.appearance = NSAppearance(named: dark ? .darkAqua : .aqua)
        guard let web = try? PreviewPage.view(for: file, folder: folder, settings: settings, frame: window.contentView!.bounds, delegate: waiter) else { return nil }
        window.contentView!.addSubview(web)
        guard PDFSmoke.wait(15, { waiter.done }), waiter.problem == nil else { print("page: \(String(describing: waiter.problem))"); return nil }
        web.navigationDelegate = nil
        return (window, web)
    }

    static func run(_ args: [String]) -> Never {
        NSApplication.shared.setActivationPolicy(.prohibited)
        let bundle = Bundle.main.builtInPlugInsURL?.appendingPathComponent("ColophonPreview.appex"), inside = bundle?.appendingPathComponent("Contents/Resources/web")
        guard let folder = inside.flatMap({ FileManager.default.fileExists(atPath: $0.path) ? $0 : nil }) ?? WebStudioController.webRoot() else { print("FAIL no page"); exit(1) }
        let domain = "io.github.aliperdehan.pdfmdedit.smoke-preview-\(getpid())", settings = UserDefaults(suiteName: domain)!
        let dir = URL(fileURLWithPath: NSTemporaryDirectory()).appendingPathComponent("pdfmdedit-smoke-preview-\(getpid())")
        try? FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)
        func finish() -> Never {
            settings.removePersistentDomain(forName: domain); try? FileManager.default.removeItem(at: dir)
            print(failed == 0 ? "all ok" : "\(failed) FAIL"); exit(failed == 0 ? 0 : 1)
        }
        if let i = args.firstIndex(of: "--png"), i + 1 < args.count, let at = args.firstIndex(of: "--smoke-preview"), at + 1 < i {
            let file = URL(fileURLWithPath: args[at + 1])
            for dark in [false, true] {
                guard let (_, web) = open(file, folder, settings, dark: dark) else { failed += 1; continue }
                for view in ["preview", "source"] {
                    _ = js(web, "PreviewPage.show('\(view)'); 1"); var done = false
                    web.takeSnapshot(with: nil) { image, _ in
                        if let t = image?.tiffRepresentation, let png = NSBitmapImageRep(data: t)?.representation(using: .png, properties: [:]) { try? png.write(to: URL(fileURLWithPath: args[i + 1]).appendingPathComponent("\(view)-\(dark ? "dark" : "light").png")) }
                        done = true
                    }
                    _ = PDFSmoke.wait(10) { done }
                }
            }
            finish()
        }

        // the extension in the app
        if let bundle, let info = NSDictionary(contentsOf: bundle.appendingPathComponent("Contents/Info.plist")) {
            check("the extension has the app's version", info["CFBundleShortVersionString"] as? String == appVersion, "\(info["CFBundleShortVersionString"] ?? "")")
            check("its name starts with the app's, as macOS wants it", (info["CFBundleIdentifier"] as? String ?? "").hasPrefix((Bundle.main.bundleIdentifier ?? "?") + "."))
            let p = Process(); p.executableURL = URL(fileURLWithPath: "/usr/bin/codesign"); p.arguments = ["--verify", "--strict", bundle.path]; try? p.run(); p.waitUntilExit()
            check("it is signed, and nothing in it changed since", p.terminationStatus == 0)
        } else { check("the extension stands in the app", false, bundle?.path ?? "no app") }

        // one set of defaults
        let defaults = (try? JSONSerialization.jsonObject(with: Data(contentsOf: folder.appendingPathComponent("preview/defaults.json")))) as? [String: String] ?? [:]
        let own = Dictionary(uniqueKeysWithValues: Settings.items.map { ($0.key, Settings.formatNumber($0.value)) } + Settings.texts.map { ($0.key, $0.value) })
        check("the page's defaults are the settings' own", !defaults.isEmpty && defaults.allSatisfy { own[$0.key] == $0.value }, "\(defaults.filter { own[$0.key] != $0.value })")
        check("and every setting of the Space Bar page is one of them", (Settings.items.filter { $0.tab == "Preview" }.map(\.key) + Settings.texts.filter { $0.tab == "Preview" }.map(\.key)).allSatisfy { defaults[$0] != nil })

        func write(_ name: String, _ data: Data) -> URL { let u = dir.appendingPathComponent(name); try? data.write(to: u); return u }
        let text = "---\ntitle: T\n---\n\n# Head\n\nA *b* $x^2$ and $\\foo$.\n\n| a | b |\n|---|---|\n| 1 | 2 |\n\n" + (1...80).map { "Paragraph \($0).\n\n" }.joined()
        let file = write("a.md", Data(text.utf8))
        if let (_, web) = open(file, folder, settings) {
            check("Markdown is shown as it will look, with the switch", js(web, "JSON.stringify(PreviewPage.state())").contains("\"view\":\"preview\",\"switch\":true"), js(web, "JSON.stringify(PreviewPage.state())"))
            check("heading, metadata, table and formula", js(web, "['h1','.front .syn-key','td','math msup'].map(s => document.querySelectorAll('#preview ' + s).length).join()") == "1,1,2,1", js(web, "document.querySelector('#preview').innerHTML.slice(0, 600)"))
            check("the switch stands beside the text, over none of it", js(web, "(() => { const s = document.querySelector('#switch').getBoundingClientRect(), p = document.querySelector('#preview p').getBoundingClientRect(); return [s.left >= p.right, s.right <= innerWidth, s.width > 0].join() })()") == "true,true,true")
            check("a formula it does not know stands as written", js(web, "document.querySelector('#preview .asis').textContent") == "$\\foo$")
            _ = js(web, "document.querySelector('#preview').scrollTop = 1e6; document.querySelector('[data-view=source]').click(); 1")
            check("a press on Source shows the text in the editor's colours, at the same place", js(web, "[PreviewPage.state().view, document.querySelectorAll('#source .syn-heading').length, document.querySelector('#source').scrollTop > 100].join()") == "source,1,true", js(web, "document.querySelector('#source').scrollTop"))
            check("the source is the file, to the letter", js(web, "document.querySelector('#source code').textContent") == text)
            check("no address is allowed", js(web, "(() => { const i = new Image(); let n = 0; document.addEventListener('securitypolicyviolation', () => n++); i.src = 'https://example.org/x.png'; window.__n = () => n; return 1; })()") == "1" && PDFSmoke.wait(5) { js(web, "__n()") != "0" })
        } else { check("the page opens", false) }

        let hostile = "<script>window.hit = 1</script> <img src=x onerror=\"window.hit = 2\"> [x](javascript:window.hit=3) ![a\"onerror=\"b](x)\n\n```x\" onclick=\"y\n</code><script>window.hit = 4</script>\n```\n\n<style>body { display: none }</style>\n"
        if let (_, web) = open(write("b.md", Data(hostile.utf8)), folder, settings) {
            check("nothing in a document runs or becomes HTML", js(web, "[window.hit === undefined, document.querySelectorAll('main script, main style, main img, main [onclick], main [onerror], main a[href]').length, getComputedStyle(document.body).display].join()") == "true,0,flex", js(web, "document.querySelector('#preview').innerHTML"))
        } else { check("the hostile page opens", false) }

        if let (_, web) = open(write("c.yaml", Data("key: value # said\n".utf8)), folder, settings) {
            check("YAML has its source only, coloured", js(web, "[PreviewPage.state().view, PreviewPage.state().switch, document.querySelectorAll('#source .syn-key').length, document.querySelectorAll('#source .syn-comment').length].join()") == "source,false,1,1")
        } else { check("the YAML page opens", false) }

        check("the window's size is a setting", PreviewPage.size(folder: folder, settings: settings) == NSSize(width: 800, height: 700))
        settings.set(640, forKey: "previewWindowWidth"); settings.set(-1, forKey: "previewWindowHeight")
        check("... and one that makes no sense counts as none", PreviewPage.size(folder: folder, settings: settings) == NSSize(width: 640, height: 700))
        settings.set("source", forKey: "previewFirst"); settings.set(18, forKey: "previewSourceSize"); settings.set(1, forKey: "previewMaxKB"); settings.set("#112233", forKey: "color.heading")
        settings.set("#FFEEDD,#101820", forKey: "previewBackground"); settings.set("serif", forKey: "previewFont"); settings.set(20, forKey: "previewSize"); settings.set(0, forKey: "previewMetadata")
        if let (_, web) = open(file, folder, settings) {
            check("the settings hold: first view, sizes, a colour of one's own, the end of a long file", js(web, "[PreviewPage.state().view, getComputedStyle(document.querySelector('#source pre')).fontSize, getComputedStyle(document.querySelector('.syn-heading')).color, document.querySelectorAll('#source .more').length].join()") == "source,18px,rgb(17, 34, 51),1", js(web, "document.querySelector('#source').textContent.slice(-80)"))
            check("... background, font, size, no metadata", js(web, "(PreviewPage.show('preview'), [getComputedStyle(document.body).backgroundColor, /New York/.test(getComputedStyle(document.body).fontFamily), getComputedStyle(document.body).fontSize, document.querySelectorAll('.front').length].join())") == "rgb(255, 238, 221),true,20px,0", js(web, "getComputedStyle(document.body).cssText.slice(0, 400)"))
        } else { check("the page with settings opens", false) }
        if let (_, web) = open(file, folder, settings, dark: true) { check("in the dark the second background", js(web, "getComputedStyle(document.body).backgroundColor + getComputedStyle(document.body).color") == "rgb(16, 24, 32)rgb(232, 232, 234)", js(web, "getComputedStyle(document.body).backgroundColor")) }
        settings.removePersistentDomain(forName: domain)

        let russian = "# Заголовок\n\nПроверка кодировки: скорость реакции растёт с температурой.\n"
        for (name, encoding) in [("windows-1251", String.Encoding.windowsCP1251), ("UTF-16", .utf16)] {
            if let (_, web) = open(write("\(name).md", russian.data(using: encoding)!), folder, settings) { check("a text in \(name) is read", js(web, "document.querySelector('#preview h1').textContent") == "Заголовок", js(web, "document.querySelector('#preview').textContent.slice(0, 80)")) }
        }
        finish()
    }
}
