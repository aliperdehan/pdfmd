import Cocoa
import PDFKit

/// `pdfmdedit --smoke-build FILE.md`: Build (command return) in an editor window, against a stand-in for pdfmd (a small script that waits a
/// second, writes a PDF and prints the record of `pdfmd --json`), so that it takes seconds and not a TeX run.
/// Checks that the text is saved before the build, that a path with a quote and spaces arrives whole, that the PDF the record names
/// is found and shown (once: the automatic reload must not read it twice) and the one of the `OK  a.md > a.pdf` line where there is no
/// record (an older pdfmd), that a Build during a build queues one more, that Shift asks for the whole document, that a failed build shows its strip with the sentence,
/// the way to the line (also in another file) and the log, that a build that runs too long is stopped with everything it started, and that a running
/// `pdfmd --watch` on the same file keeps the build from running twice. `--real` also builds with the pdfmd that is installed; `--png DIR`
/// draws the window's content with the strip, off screen, in the light and the dark appearance.
enum BuildSmoke {
    static func spin(_ s: Double) { RunLoop.current.run(until: Date().addingTimeInterval(s)) }

    static func run(_ path: String, real: Bool) {
        NSApplication.shared.setActivationPolicy(.prohibited)
        Settings.store.set(100, forKey: "pdfReloadDebounceMs")

        var failures = 0
        func check(_ name: String, _ ok: Bool, _ detail: String = "") {
            print("\(ok ? "ok  " : "FAIL") \(name) \(detail)")
            if !ok { failures += 1 }
        }
        let fm = FileManager.default
        let dir = URL(fileURLWithPath: NSTemporaryDirectory()).appendingPathComponent("pdfmdedit-smoke-build-\(getpid())")
        try! fm.createDirectory(at: dir, withIntermediateDirectories: true)
        defer { try? fm.removeItem(at: dir) }

        // a file of parts/ is built as part of ../report.md: pdfmd's line names that source, and the PDF is beside it, not beside the part
        let partsDir = dir.appendingPathComponent("report-folder/parts")
        try! fm.createDirectory(at: partsDir, withIntermediateDirectories: true)
        let partial = dir.appendingPathComponent("report-folder/report.results.pdf")
        try! Data("%PDF".utf8).write(to: partial)
        let partsFile = partsDir.appendingPathComponent("45-results.md")
        let partialLine = "WARN something\nOK    ../report.md > report.results.pdf  in 45.4 s  (lualatex)\n"
        check("a partial build's PDF is found beside the report, not beside the part", PdfmdBuild.madeFile(output: partialLine, source: partsFile)?.standardizedFileURL.path == partial.standardizedFileURL.path,
              PdfmdBuild.madeFile(output: partialLine, source: partsFile)?.lastPathComponent ?? "nil")
        check("a plain build's PDF is still found beside the source", PdfmdBuild.madeFile(output: "OK    45-results.md > 45-results.pdf  in 1.0 s  (typst)\n", source: partsFile) == nil)

        // the stand-in for pdfmd and the PDF it "makes"
        let fixture = dir.appendingPathComponent("fixture.pdf")
        let pdf = PDFDocument()
        for _ in 0..<3 { pdf.insert(PDFPage(image: NSImage(size: NSSize(width: 200, height: 260), flipped: false) { r in NSColor.white.setFill(); r.fill(); return true })!, at: pdf.pageCount) }
        pdf.write(to: fixture)
        let script = dir.appendingPathComponent("fakepdfmd-marker.sh")
        // its OK line names a wrong file on purpose: what is shown must come from the record
        try! #"""
        #!/bin/sh
        [ "$1" = --json ] || { echo "no --json" >&2; exit 9; }
        shift
        escaped() { printf '%s' "$1" | sed 's/\\/\\\\/g; s/"/\\"/g'; }
        sleep "${FAKE_SLEEP:-1}"
        stem="${1%.*}"
        printf '%s\n' "$2" >> "$FAKE_FIXTURE.asked"
        if [ -n "$FAKE_ERROR_LINE" ]; then
          echo "WARN  the first engine failed" >&2
          printf '{"api": 1, "error": {"id": "build-failed", "message": "Error producing PDF.\\n! Undefined control sequence.", "fix": null, "summary": "Undefined control sequence: \\\\nosuch"}, "outputs": [], "warnings": [{"id": "tex-retry", "source": null, "line": null}, {"id": "tex-error-location", "source": "%s", "line": %s}]}\n' "$(escaped "${FAKE_ERROR_FILE:-$1}")" "$FAKE_ERROR_LINE"
          exit 1
        fi
        cp "$FAKE_FIXTURE" "$stem.pdf" || exit 3
        echo "OK    $(basename "$1") > wrong.pdf  in 1.0 s  (stand-in)" >&2
        notice=null
        [ -n "$FAKE_NOTICE_LINE" ] && notice="{\"id\": \"engine-fallback\", \"summary\": \"Built with typst, because lualatex failed.\", \"source\": \"$(escaped "$1")\", \"line\": $FAKE_NOTICE_LINE}"
        printf 'a word of the login shell\n{"api": 1, "error": null, "outputs": [{"path": "%s.pdf", "format": "pdf"}], "warnings": [{"id": "x", "source": "/x.md", "line": 1}], "notice": %s}\n' "$(escaped "$stem")" "$notice"
        exit "${FAKE_EXIT:-0}"
        """#.write(to: script, atomically: true, encoding: .utf8)
        let older = dir.appendingPathComponent("olderpdfmd.sh")
        try! #"""
        #!/bin/sh
        [ "$1" = --json ] && shift
        cp "$FAKE_FIXTURE" "${1%.*}.pdf" || exit 3
        echo "OK    $(basename "$1") > $(basename "${1%.*}").pdf  in 1.0 s  (stand-in)"
        """#.write(to: older, atomically: true, encoding: .utf8)
        for file in [script, older] { try! fm.setAttributes([.posixPermissions: 0o755], ofItemAtPath: file.path) }
        setenv("FAKE_FIXTURE", fixture.path, 1)

        // pure parts: the record, the report line, the watcher
        func record(_ s: String) -> PdfmdBuild.Record? { PdfmdBuild.record(Data(s.utf8), folder: URL(fileURLWithPath: "/x/y"))?.record }
        check("record: relative and home paths are found", record(#"{"api": 1, "error": null, "outputs": [{"path": "../a.pdf"}]}"#)?.output?.path == "/x/a.pdf"
              && record(#"{"api": 1, "error": null, "outputs": [{"path": "~/a.pdf"}]}"#)?.output?.path == NSHomeDirectory() + "/a.pdf")
        check("record: the PDF is taken before another output", record(#"{"api": 1, "error": null, "outputs": [{"path": "/a.html", "format": "html"}, {"path": "/a.pdf", "format": "pdf"}]}"#)?.output?.path == "/a.pdf")
        let noSummary = record(#"{"api": 1, "error": {"message": "First line.\nSecond."}}"#)
        check("record: without a summary the first line of the message is the sentence", noSummary?.failed == true && noSummary?.sentence == "First line.")
        check("record: nothing, words or another object is no record", record("") == nil && record("OK    a.md > a.pdf") == nil && record(#"{"a": 1}"#) == nil && record("{broken") == nil)
        let src = URL(fileURLWithPath: "/x/doc.md")
        check("watcher: pdfmd --watch on this file", PdfmdBuild.watcher(for: src, listing: "  python3 /p/pdfmd.py --margin 1 --watch /x/doc.md\n/bin/zsh") != nil)
        check("watcher: pdfmd -w on this file", PdfmdBuild.watcher(for: src, listing: "python3 pdfmd.py -w doc.md") != nil)
        check("watcher: another file is not it", PdfmdBuild.watcher(for: src, listing: "python3 pdfmd.py --watch other.md") == nil)
        check("watcher: a plain build is not it", PdfmdBuild.watcher(for: src, listing: "python3 pdfmd.py doc.md") == nil)
        check("watcher: not pdfmd is not it", PdfmdBuild.watcher(for: src, listing: "tail --watch doc.md") == nil)

        // the document, with a name that a careless script would break on
        let md = dir.appendingPathComponent("it's a \"doc\" $x.md")
        try! fm.copyItem(at: URL(fileURLWithPath: path), to: md)
        guard let doc = Smoke.open(md), let c = doc.controller else { print("FAIL open"); exit(1) }
        let b = c.builder
        b.displayWindows = false
        b.commandOverride = script.path
        let tv = c.parts.textView
        func wait(_ t: Double, _ cond: () -> Bool) -> Bool { PDFSmoke.wait(t, cond) }
        func finishBuild(_ t: Double = 30) -> Bool { let n = b.builds; return wait(t) { b.builds > n && !b.running } }

        // the bar: the name with the folder under it, Build with the file it will make, nothing that does nothing
        let frameBar = c.bar
        check("the bar has the file's folder under its name", c.window?.title == md.lastPathComponent && c.window?.subtitle == dir.lastPathComponent, "\(c.window?.title ?? "") / \(c.window?.subtitle ?? "")")
        check("a file of parts/ names both folders", EditorWindowController.place(of: URL(fileURLWithPath: "/a/thesis/parts/01.md")) == "thesis/parts" && EditorWindowController.place(of: nil) == "")
        let buildKey = Shortcuts.label(Shortcuts.current().keys["file.build"] ?? "?")
        check("Build says which file it makes, and its key", frameBar.buildItem?.title == "Build" && frameBar.buildItem?.toolTip == "Build \(md.lastPathComponent) (\(buildKey))", frameBar.buildItem?.toolTip ?? "nil")
        if let menu = frameBar.buildItem?.menu {
            frameBar.menuNeedsUpdate(menu)
            check("its menu has the whole document, the log and the exports, under the table's names", menu.items.map(\.title) == ["Build", "Build the Whole Document", "", "Show Build Log", "Export As"]
                  && menu.items[1].keyEquivalentModifierMask == [.command, .shift] && (menu.items[4].submenu?.items.count ?? 0) > 3, "\(menu.items.map(\.title))")
        }

        // 1. edited text is saved first, the path arrives whole, the PDF named by pdfmd is found and opened
        tv.insertText("SAVED-BEFORE-BUILD\n", replacementRange: NSRange(location: 0, length: 0))
        spin(0.3)   // the undo group closes, and the change count with it
        check("the document is edited", doc.isDocumentEdited)
        c.studio.show(growWindow: false)
        c.studio.setMode(pdf: true)
        b.request()
        var sawRunning = false
        _ = wait(10) { sawRunning = b.running; return b.running }
        check("a build is running", sawRunning)
        check("the pane says that the PDF is being made", c.studio.pane?.noPDF.isHidden == false && c.studio.pane?.noPDF.stringValue == "Building…", c.studio.pane?.noPDF.stringValue ?? "")
        c.studio.setMode(pdf: false)
        c.studio.hide()
        check("Build is Stop meanwhile", frameBar.buildItem?.title == "Stop", frameBar.buildItem?.title ?? "")
        check("the subtitle says Building", c.window?.subtitle.hasPrefix("Building") == true, c.window?.subtitle ?? "")
        check("the build finished", finishBuild(), b.lastResult.map { "status \($0.status) \($0.output)" } ?? "nil")
        let onDisk = (try? String(contentsOf: md, encoding: .utf8)) ?? ""
        check("the text was saved before the build", onDisk.hasPrefix("SAVED-BEFORE-BUILD"))
        check("the build succeeded with the odd file name", b.lastResult?.ok == true, b.lastResult?.output ?? "")
        let made = md.deletingPathExtension().appendingPathExtension("pdf")
        check("the PDF named in the record is the one found", b.lastResult?.made?.standardizedFileURL.path == made.standardizedFileURL.path, b.lastResult?.made?.path ?? "nil")
        check("the subtitle says it was built", c.window?.subtitle.hasPrefix("Built") == true, c.window?.subtitle ?? "")
        func openViewer() -> PDFViewerDocument? { NSDocumentController.shared.documents.compactMap { $0 as? PDFViewerDocument }.first }
        _ = wait(5) { openViewer() != nil }
        let viewer = openViewer()
        check("the log has pdfmd's lines, the shell's word and not the record", b.log.string.contains("wrong.pdf") && b.log.string.contains("login shell") && !b.log.string.contains("\"api\""), b.log.string)
        check("the PDF was opened (setting buildOpensPDF)", viewer != nil)
        tv.insertText("x", replacementRange: NSRange(location: 0, length: 0))
        spin(0.3)
        check("editing clears the old build message: the folder is back", c.window?.subtitle == dir.lastPathComponent, c.window?.subtitle ?? "")
        check("and the button says Build again", frameBar.buildItem?.title == "Build", frameBar.buildItem?.title ?? "")

        // Stop: the build and what it started end, no strip, and one that was asked for meanwhile is forgotten
        setenv("FAKE_SLEEP", "20", 1)
        let nStop = b.builds
        frameBar.pressBuild(nil)
        check("a long build runs", wait(10) { b.running } && wait(10) { c.window?.subtitle.hasPrefix("Building") == true })
        spin(0.5)
        b.request()
        let pressed = Date()
        frameBar.pressBuild(nil)
        check("Stop ends it", wait(10) { !b.running } && b.builds == nStop + 1 && b.lastResult?.ok == false, String(format: "%.1f s", Date().timeIntervalSince(pressed)))
        spin(0.5)
        check("it says so and nothing more, and the queued build is forgotten", c.window?.subtitle == "Build stopped" && c.strip.isHidden && !b.running && b.builds == nStop + 1, c.window?.subtitle ?? "")
        unsetenv("FAKE_SLEEP")

        // 2. a second build while the PDF is open: shown again exactly once
        let before = viewer?.reloads ?? -1
        b.request()
        check("the second build finished", finishBuild())
        spin(1.5)   // the automatic reload's pause, and then some
        check("the open PDF was read again exactly once", viewer?.reloads == before + 1, "\(before) -> \(viewer?.reloads ?? -1)")

        // 3. Build during a build: one more build, however often it is pressed
        let n3 = b.builds
        b.request(); spin(0.3)
        b.request(); b.request(); b.request()
        check("the subtitle says the next build is queued", c.window?.subtitle.contains("queued") == true, c.window?.subtitle ?? "")
        _ = wait(30) { b.builds >= n3 + 2 && !b.running }
        spin(0.5)
        check("three presses during a build make exactly one more build", b.builds == n3 + 2, "builds \(b.builds - n3)")

        // 3b. the menu's two commands: this file, and with Shift the whole document it belongs to; the last one asked for during a build is the next
        func asked() -> [String] { ((try? String(contentsOfFile: fixture.path + ".asked", encoding: .utf8)) ?? "").components(separatedBy: "\n").dropLast() }
        check("a plain build asks for nothing more", asked().allSatisfy { $0.isEmpty } && !asked().isEmpty, "\(asked())")
        let n3b = asked().count
        c.buildWholeDocument(nil)
        check("the subtitle says it is the whole document", wait(5) { c.window?.subtitle == "Building the whole document…" }, c.window?.subtitle ?? "")
        c.buildDocument(nil); c.buildWholeDocument(nil)
        _ = wait(30) { asked().count >= n3b + 2 && !b.running }
        check("Shift builds the whole document, now and when it was asked for during a build", Array(asked().dropFirst(n3b)) == ["--whole", "--whole"], "\(asked())")
        check("the log has the option", b.log.string.contains(".md --whole\n"), b.log.string)
        tv.insertText("w", replacementRange: NSRange(location: 0, length: 0))
        spin(0.3)
        c.buildWholeDocument(nil)
        check("edited text is saved before the whole document is built", finishBuild() && !doc.isDocumentEdited && asked().last == "--whole")
        check("only a pdfmd from before --whole is too old for it", !PdfmdTool.newer(PdfmdBuild.wholeSince, than: "3.35.105") && PdfmdTool.newer(PdfmdBuild.wholeSince, than: "3.35.104"))

        // 4. a failing command shows its log and says so
        b.commandOverride = "false"
        b.request()
        check("the failing build finished", finishBuild())
        check("it failed with status 1", b.lastResult?.ok == false && b.lastResult?.status == 1, "\(b.lastResult?.status ?? 99)")
        check("the subtitle says it failed", c.window?.subtitle.hasPrefix("Build failed") == true, c.window?.subtitle ?? "")
        check("without a record the strip has the status and the log", !c.strip.isHidden && c.strip.text == "The PDF was not built (exit status 1)." && c.strip.titles == ["Show Log"], "\(c.strip.text) \(c.strip.titles)")
        check("the log has the command", b.log.string.contains("$ false"), b.log.string)
        tv.insertText("y", replacementRange: NSRange(location: 0, length: 0))
        spin(0.3)
        check("editing keeps a failure message", c.window?.subtitle.hasPrefix("Build failed") == true)

        // 4b. a failure with a record: the strip takes its room from the text, says the sentence and leads to the line
        b.commandOverride = script.path
        setenv("FAKE_SLEEP", "0", 1)
        tv.insertText(String(repeating: "a line\n", count: 200), replacementRange: NSRange(location: 0, length: 0))
        spin(0.3)
        setenv("FAKE_ERROR_LINE", "120", 1)
        b.request()
        check("the build with an error in line 120 finished", finishBuild())
        let bar = c.statusBar.frame.height, whole = c.content.bounds.height
        check("the strip is shown between the text and the status bar", !c.strip.isHidden && c.strip.frame.height > 20 && c.strip.frame.minY == bar
              && c.content.editor.frame.minY == c.strip.frame.maxY && c.content.editor.frame.maxY == whole, "\(c.strip.frame) \(c.content.editor.frame)")
        check("it has the record's sentence", c.strip.text == "The PDF was not built. Undefined control sequence: \\nosuch", c.strip.text)
        check("it offers the line and the log", c.strip.titles == ["Go to Line 120", "Show Log"], "\(c.strip.titles)")
        check("the log did not open by itself", !b.log.panel.isVisible)
        func caretLine(_ view: NSTextView) -> Int { (view.string as NSString).substring(to: view.selectedRange().location).filter { $0 == "\n" }.count + 1 }
        // both bars follow the appearance, as the text does: three points of the same background, beside the text, in the strip, in the status bar
        let pictures = CommandLine.arguments.firstIndex(of: "--png").flatMap { $0 + 1 < CommandLine.arguments.count ? URL(fileURLWithPath: CommandLine.arguments[$0 + 1]) : nil }
        for (name, look) in [("light", NSAppearance.Name.aqua), ("dark", .darkAqua), ("light again", .aqua)] {
            NSApp.appearance = NSAppearance(named: look)
            spin(0.3)
            c.content.layoutSubtreeIfNeeded()
            guard let rep = c.content.bitmapImageRepForCachingDisplay(in: c.content.bounds) else { check("the window is drawn, \(name)", false); continue }
            c.content.cacheDisplay(in: c.content.bounds, to: rep)
            if let pictures { try? rep.representation(using: .png, properties: [:])?.write(to: pictures.appendingPathComponent("strip-\(name).png")) }
            let scale = CGFloat(rep.pixelsHigh) / whole
            func pixel(_ x: CGFloat, _ y: CGFloat) -> [Int] {   // y from the bottom, as the views count it
                let p = rep.colorAt(x: Int(x * scale), y: Int((whole - y) * scale))?.usingColorSpace(.sRGB)
                return [p?.redComponent, p?.greenComponent, p?.blueComponent].map { Int((($0 ?? -1) * 255).rounded()) }
            }
            let text = pixel(500, whole / 2), strip = pixel(5, c.strip.frame.midY), status = pixel(5, bar / 2)
            /// Something is written there: a bar that paints over its neighbours leaves nothing but background.
            func written(_ r: NSRect) -> Bool {
                let back = pixel(500, whole / 2)
                for x in stride(from: r.minX, to: r.maxX, by: 1) { for y in stride(from: r.minY + 2, to: r.maxY - 2, by: 1) where pixel(x, y) != back { return true } }
                return false
            }
            check("the text, the line numbers, the strip and the status bar are drawn, \(name)", written(NSRect(x: 50, y: whole - 60, width: 60, height: 50)) && written(NSRect(x: 5, y: whole - 60, width: 25, height: 50))
                  && written(NSRect(x: 40, y: c.strip.frame.minY, width: 200, height: c.strip.frame.height)) && written(NSRect(x: 12, y: 0, width: 100, height: bar)))
            check("the strip and the status bar have the text's background, \(name)", text == strip && text == status && (text[0] > 128) == (look == .aqua), "\(text) \(strip) \(status)")
        }
        // the frame of the window goes with the theme, the text's colours with the system (the colours are those CotEditor shows, a little lighter than in the theme's file)
        NSApp.appearance = NSAppearance(named: .aqua)
        func look() -> String {
            var ground = ""
            c.parts.textView.effectiveAppearance.performAsCurrentDrawingAppearance { ground = Palette.hex(c.parts.textView.backgroundColor) }
            return "\(Palette.isDark(c.window!.effectiveAppearance) ? "dark" : "light") \(ground)"
        }
        check("a light theme leaves the window light", look() == "light #FBFBFB", look())
        Settings.set("theme", "Lakritz")
        check("a dark theme makes the window dark, with its own colours and not those of the theme for the dark appearance", look() == "dark #1A1A1A", look())
        Settings.set("themeWindow", 0)
        check("themeWindow = 0 leaves the window with the system", look() == "light #1A1A1A", look())
        Settings.set("themeWindow", nil)
        NSApp.appearance = NSAppearance(named: .darkAqua); spin(0.1)
        check("the system goes dark: the other theme, although the window was dark already", look() == "dark #292929", look())
        Settings.set("theme", nil)
        NSApp.appearance = nil
        c.strip.press("Go to Line 120")
        spin(0.1)               // TextKit 2 lays a far-away place out after the call; asked at once, the text is still at its top and the line has no place
        check("the caret is at the start of line 120", caretLine(tv) == 120 && (tv.string as NSString).character(at: tv.selectedRange().location - 1) == 10, "line \(caretLine(tv))")
        // asked of the text view, not of a layout manager: that would switch TextKit 2 off
        let onScreen = tv.firstRect(forCharacterRange: NSRange(location: tv.selectedRange().location, length: 1), actualRange: nil)
        if let w = c.window {
            let y = tv.convert(w.convertFromScreen(onScreen), from: nil), seen = tv.visibleRect
            check("and the line is in view, away from the edges", onScreen.height > 0 && seen.minY + 60 < y.minY && y.maxY + 60 < seen.maxY, "\(y) in \(seen)")
        }
        c.goTo(line: 1); check("line 1 is the start", tv.selectedRange().location == 0)
        c.goTo(line: 1_000_000); check("a line past the end is the last one", caretLine(tv) == tv.string.filter { $0 == "\n" }.count + 1)
        let onePage = c.content.editor.frame.height
        c.strip.show(String(repeating: "A long sentence that needs more than one line. ", count: 12), actions: [])
        check("a long sentence makes the strip higher, three lines at most", c.strip.frame.height > 40 && c.strip.frame.height < 80 && c.content.editor.frame.height < onePage, "\(c.strip.frame.height)")
        // the error is in another file
        try! "one\ntwo\nthree\n".write(to: partsFile, atomically: true, encoding: .utf8)
        setenv("FAKE_ERROR_FILE", partsFile.path, 1); setenv("FAKE_ERROR_LINE", "2", 1)
        b.request()
        check("the build with an error in a part finished", finishBuild())
        check("the button names the other file", c.strip.titles.first == "Go to Line 2 of 45-results.md", "\(c.strip.titles)")
        c.strip.press("Go to Line 2 of 45-results.md")
        func part() -> EditorDocument? { NSDocumentController.shared.documents.compactMap { $0 as? EditorDocument }.first { $0.fileURL?.lastPathComponent == "45-results.md" } }
        _ = wait(5) { part()?.controller != nil }
        check("it opens there", part()?.controller.map { caretLine($0.parts.textView) } == 2)
        part()?.close()
        unsetenv("FAKE_ERROR_FILE"); unsetenv("FAKE_ERROR_LINE")
        // the next build takes the strip away; status 3 (--exit-degraded) is a success when the record has no error
        setenv("FAKE_EXIT", "3", 1)
        b.request()
        check("the next build finished", finishBuild())
        check("status 3 with a PDF is a success", b.lastResult?.ok == true && b.lastResult?.status == 3 && b.lastResult?.made != nil, "\(b.lastResult?.status ?? 99)")
        check("the strip is gone and the text has its room back", c.strip.isHidden && c.strip.frame.height == 0 && c.content.editor.frame.minY == bar)
        unsetenv("FAKE_EXIT")
        // built, but another engine had to do it: the same strip, and the build is still a success
        setenv("FAKE_NOTICE_LINE", "7", 1)
        b.request()
        check("the build by another engine finished", finishBuild())
        check("it is a success, and the strip says what happened and where", b.lastResult?.ok == true && c.window?.subtitle.hasPrefix("Built") == true && !c.strip.isHidden
              && c.strip.text == "Built with typst, because lualatex failed." && c.strip.titles == ["Go to Line 7", "Show Log"], "\(c.strip.text) \(c.strip.titles)")
        c.strip.press("Go to Line 7")
        check("the caret is on that line", caretLine(tv) == 7, "line \(caretLine(tv))")
        unsetenv("FAKE_NOTICE_LINE")
        // a pdfmd that gives no record: its OK line, as before
        b.commandOverride = older.path
        b.request()
        check("a build without a record finished", finishBuild())
        check("its PDF is found by the OK line", b.lastResult?.ok == true && b.lastResult?.record == nil && b.lastResult?.made?.standardizedFileURL.path == made.standardizedFileURL.path, b.lastResult?.made?.path ?? "nil")
        tv.setSelectedRange(NSRange(location: 0, length: 0))
        tv.insertText("y", replacementRange: NSRange(location: 0, length: 0))
        spin(0.3)

        // 5. a build that runs too long is stopped, with its children
        Settings.store.set(1, forKey: "buildTimeout")
        setenv("FAKE_SLEEP", "30", 1)
        b.commandOverride = script.path
        let t5 = Date()
        b.request()
        check("the long build finished (was stopped)", finishBuild(15))
        let took = Date().timeIntervalSince(t5)
        check("it was stopped by the timeout, not by running out", b.lastResult?.timedOut == true && took < 12, String(format: "%.1f s", took))
        check("the strip says why", c.strip.text == "The build was stopped after 1 s." && c.strip.titles == ["Show Log"], "\(c.strip.text) \(c.strip.titles)")
        spin(0.5)
        let ps = Process(); ps.executableURL = URL(fileURLWithPath: "/usr/bin/pgrep"); ps.arguments = ["-f", "fakepdfmd-marker"]
        let pipe = Pipe(); ps.standardOutput = pipe
        try? ps.run(); ps.waitUntilExit()
        let left = String(decoding: pipe.fileHandleForReading.readDataToEndOfFile(), as: UTF8.self).trimmingCharacters(in: .whitespacesAndNewlines)
        check("nothing of the stopped build keeps running", left.isEmpty, left)
        Settings.store.removeObject(forKey: "buildTimeout")
        setenv("FAKE_SLEEP", "1", 1)

        // 6. a pdfmd --watch on the same file: Build only saves
        let watcher = Process()
        watcher.executableURL = URL(fileURLWithPath: "/bin/sh")
        watcher.arguments = ["-c", "sleep 60; :", "pdfmd", "--watch", md.lastPathComponent]
        watcher.currentDirectoryURL = dir   // BuildWatcher (0.3.11) resolves a relative file name against the process's own folder
        try! watcher.run()
        spin(0.3)
        let n6 = b.builds
        tv.insertText("z", replacementRange: NSRange(location: 0, length: 0))
        spin(0.3)
        b.request()
        spin(2)
        check("with a watcher running, no build starts", b.builds == n6 && !b.running)
        check("and the subtitle says the watcher does it", c.window?.subtitle.contains("watching") == true, c.window?.subtitle ?? "")
        check("the text was saved all the same", ((try? String(contentsOf: md, encoding: .utf8)) ?? "").hasPrefix("zy"), String(((try? String(contentsOf: md, encoding: .utf8)) ?? "").prefix(10)))
        let watched = b.builds
        b.request(whole: true)
        check("the whole document is built: the watcher may be of a part", wait(30) { b.builds > watched && !b.running })
        Settings.store.set(1, forKey: "buildWhenWatched")
        b.request()
        check("the setting builds all the same", finishBuild())
        watcher.terminate()
        watcher.waitUntilExit()

        // 7. no pdfmd at all: said, not silent
        b.commandOverride = nil
        Settings.store.set("definitely-not-a-pdfmd-command", forKey: "pdfmdCommand")
        b.request()
        check("a pdfmd command that does not answer is reported", finishBuild(40) && b.lastResult?.couldNotStart != nil && c.window?.subtitle == "Build failed" && c.strip.text.contains("does not answer"), c.strip.text)
        Settings.store.removeObject(forKey: "pdfmdCommand")

        // 8. the pdfmd that is installed, in the environment a Dock launch has (run with env -i for that)
        if real {
            let tiny = dir.appendingPathComponent("real.md")
            try! "# Real build\n\nHello from the self-test.\n".write(to: tiny, atomically: true, encoding: .utf8)
            guard let rdoc = Smoke.open(tiny), let rc = rdoc.controller else { print("FAIL open real"); exit(1) }
            rc.builder.displayWindows = false
            rc.builder.request()
            let end = Date().addingTimeInterval(180)
            while rc.builder.builds == 0 && Date() < end { spin(0.1) }
            let r = rc.builder.lastResult
            print("   real build: status \(r?.status ?? -9), \(String(format: "%.1f", r?.seconds ?? 0)) s, made \(r?.made?.lastPathComponent ?? "nothing"), PATH \(ProcessInfo.processInfo.environment["PATH"] ?? "unset")")
            check("a real pdfmd build made a PDF", r?.ok == true && r?.made != nil && r?.record != nil, r?.output ?? "")
            let rtv = rc.parts.textView
            rtv.insertText("\nA formula: $\\nosuchmacro{x}$\n", replacementRange: NSRange(location: (rtv.string as NSString).length, length: 0))
            spin(0.3)
            Settings.store.set("-e lualatex", forKey: "buildArguments")
            rc.builder.request()
            let end2 = Date().addingTimeInterval(180)
            while rc.builder.builds < 2 && Date() < end2 { spin(0.1) }
            check("a real error is told with its line", rc.strip.text == "The PDF was not built. Undefined control sequence: \\nosuchmacro" && rc.strip.titles.first == "Go to Line 5", "\(rc.strip.text) \(rc.strip.titles)")
            Settings.store.removeObject(forKey: "buildArguments")
            rdoc.close()
        }

        doc.close()
        for d in NSDocumentController.shared.documents { d.close() }
        print(failures == 0 ? "BUILD SMOKE OK" : "BUILD SMOKE FAILED (\(failures))")
        exit(failures == 0 ? 0 : 1)
    }
}
