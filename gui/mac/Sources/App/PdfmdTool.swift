import Foundation

/// The pdfmd the app works with. Several can exist side by side (a release installed by Homebrew or pipx, a checkout that the
/// terminal reaches through an alias), and they differ in version; the app takes the newest it finds, unless the setting
/// `pdfmdCommand` names one: then that one, whatever its version.
///
/// Everything is asked of a login shell, because an app started from the Dock has almost no PATH: `whence -ap pdfmd` lists every
/// `pdfmd` on the shell's PATH, and zsh's alias table gives the terminal's own alias.
enum PdfmdTool {
    struct Found: Codable {
        let command: String   // as a shell runs it
        let version: String
        let shown: String     // where it is, for people: a path with ~, or the alias's command
    }

    struct Resolved: Codable {
        var best: Found?
        var others: [Found] = []
        var explicit = false
        var failedCommand: String?   // the setting names something that does not answer
    }

    static var setting: String { Settings.string("pdfmdCommand").trimmingCharacters(in: .whitespacesAndNewlines) }

    /// Numeric order of versions ("3.10.0" is newer than "3.9.9").
    static func newer(_ a: String, than b: String) -> Bool {
        func parts(_ v: String) -> [Int] { v.split(whereSeparator: { !$0.isNumber }).compactMap { Int($0) } }
        let x = parts(a), y = parts(b)
        for i in 0..<max(x.count, y.count) {
            let p = i < x.count ? x[i] : 0, q = i < y.count ? y[i] : 0
            if p != q { return p > q }
        }
        return false
    }

    /// Every pdfmd command the shell knows, the alias first.
    static func candidates(timeout: Double? = nil) -> [(command: String, shown: String)] {
        let out = discovery(#"if (( ${+aliases[pdfmd]} )); then print -r -- "pdfmd=${aliases[pdfmd]}"; fi; whence -ap pdfmd 2>/dev/null"#, command: "", interactive: true, timeout: timeout)
        var list: [(String, String)] = []
        var seen = Set<String>()
        let home = NSHomeDirectory()
        for raw in out.split(separator: "\n") {
            let line = String(raw)
            if line.hasPrefix("pdfmd=") {
                let cmd = String(line.dropFirst("pdfmd=".count))
                if !cmd.isEmpty, seen.insert(cmd).inserted { list.append((cmd, cmd)) }
            } else if line.hasPrefix("/") {
                let real = (line as NSString).resolvingSymlinksInPath
                guard seen.insert(real).inserted else { continue }
                let shown = line.hasPrefix(home) ? "~" + line.dropFirst(home.count) : line
                list.append(("'" + line.replacingOccurrences(of: "'", with: "'\\''") + "'", shown))
            }
        }
        return list
    }

    /// Runs `command --version` and reads the number out of the answer (nil when it does not answer with one).
    static func probe(_ command: String, timeout: Double? = nil) -> String? {
        let out = discovery("eval \"$PDFMD_CMD --version\" 2>&1", command: command, interactive: false, timeout: timeout)
        return version(in: out)
    }

    /// The number in the line `pdfmd N.N.N`; any other number in the answer (Python's in an error, a file's name) is none of pdfmd's.
    static func version(in answer: String) -> String? {
        for line in answer.split(whereSeparator: \.isNewline) {
            let words = line.split(separator: " ")
            if words.count >= 2, words[0] == "pdfmd", words[1].range(of: #"^\d+\.\d+\.\d+"#, options: .regularExpression) != nil { return String(words[1]) }
        }
        return nil
    }

    /// The setting if it is set, else the newest of what is found (a tie goes to the one found first: the alias, the checkout).
    static func resolve(explicit: String? = nil) -> Resolved {
        let named = (explicit ?? setting).trimmingCharacters(in: .whitespacesAndNewlines)
        if !named.isEmpty {
            guard let v = probe(named) else { return Resolved(best: nil, others: [], explicit: true, failedCommand: named) }
            return Resolved(best: Found(command: named, version: v, shown: named), others: [], explicit: true, failedCommand: nil)
        }
        var found: [Found] = []
        for c in candidates() {
            if let v = probe(c.command) { found.append(Found(command: c.command, version: v, shown: c.shown)) }
        }
        var best: Found?
        for f in found where best == nil || newer(f.version, than: best!.version) { best = f }
        return Resolved(best: best, others: found.filter { $0.command != best?.command }, explicit: false, failedCommand: nil)
    }

    private static let lock = NSLock()
    private static var cache: (when: Date, setting: String, resolved: Resolved)?
    static var persistDiscovery = ProcessInfo.processInfo.environment["COLOPHON_DOMAIN"] == nil

    /// How long an answer is kept (`toolCacheSeconds`).
    private static var keep: Double { Settings.number("toolCacheSeconds") }

    private struct OnDisk: Codable { let when: Date; let setting: String; let resolved: Resolved }
    private static var cacheFile: URL {
        FileManager.default.urls(for: .cachesDirectory, in: .userDomainMask)[0]
            .appendingPathComponent("io.github.aliperdehan.pdfmdedit/pdfmd-found.json")
    }

    /// `resolve()` remembered (it starts a shell and runs every pdfmd: about two seconds), in memory and in a file, so that the
    /// command line (`colophon render`, a new process every time) does not ask again; forgotten when the setting changes.
    /// The app asks once at launch, so the About box opens at once.
    static func cachedResolve() -> Resolved {
        lock.lock(); defer { lock.unlock() }
        if let c = cache, c.setting == setting, Date().timeIntervalSince(c.when) < keep { return c.resolved }
        if persistDiscovery, let data = try? Data(contentsOf: cacheFile), let d = try? JSONDecoder().decode(OnDisk.self, from: data),
           d.setting == setting, Date().timeIntervalSince(d.when) < keep {
            cache = (d.when, d.setting, d.resolved)
            return d.resolved
        }
        let r = resolve()
        let now = Date()
        cache = (now, setting, r)
        if persistDiscovery, r.best != nil, let data = try? JSONEncoder().encode(OnDisk(when: now, setting: setting, resolved: r)) {
            try? FileManager.default.createDirectory(at: cacheFile.deletingLastPathComponent(), withIntermediateDirectories: true)
            try? data.write(to: cacheFile, options: .atomic)
        }
        return r
    }

    /// Where programs are, for `colophon check`: the first of each name on the login shell's PATH.
    static func locate(_ names: [String]) -> [String: String] {
        let out = discovery(names.map { "print -r -- \($0)=$(whence -p \($0) 2>/dev/null)" }.joined(separator: "; "), command: "", interactive: true)
        var found: [String: String] = [:]
        for line in out.split(separator: "\n") {
            let parts = line.split(separator: "=", maxSplits: 1).map(String.init)
            if parts.count == 2, parts[1].hasPrefix("/") { found[parts[0]] = parts[1] }
        }
        return found
    }

    /// The first line of `program --version`, for `colophon check`.
    static func versionLine(_ path: String) -> String {
        let out = discovery("\"$PDFMD_CMD\" --version 2>&1 | head -1", command: path, interactive: false)
        return out.trimmingCharacters(in: .whitespacesAndNewlines)
    }

    private static var pandocCache: (when: Date, setting: String, path: String?)?

    /// The pandoc the live preview runs (the setting `pandocCommand`, a path; else the first `pandoc` on the login shell's PATH), as an
    /// absolute path. Cached like `cachedResolve`; the first answer starts a shell, so not on the main thread.
    static func pandoc() -> String? {
        let named = Settings.string("pandocCommand").trimmingCharacters(in: .whitespacesAndNewlines)
        lock.lock(); defer { lock.unlock() }
        if let c = pandocCache, c.setting == named, Date().timeIntervalSince(c.when) < keep { return c.path }
        var path: String?
        if !named.isEmpty {
            let expanded = (named as NSString).expandingTildeInPath
            path = FileManager.default.isExecutableFile(atPath: expanded) ? expanded : nil
        } else {
            let out = discovery("whence -p pandoc 2>/dev/null", command: "", interactive: true)
            path = out.split(separator: "\n").map { $0.trimmingCharacters(in: .whitespaces) }.first { $0.hasPrefix("/") }
        }
        pandocCache = (Date(), named, path)
        return path
    }

    /// The one line the About box shows: which pdfmd Colophon uses.
    static func aboutHead() -> String {
        let r = cachedResolve()
        if r.failedCommand != nil { return "pdfmd: the command in Settings does not answer" }
        guard let best = r.best else { return "pdfmd: not found" }
        let head = "pdfmd \(best.version)"
        return head + (checkoutWarning(command: best.command, running: appVersion).map { "\n" + $0 } ?? "")
    }

    static func checkoutWarning(command: String, running: String) -> String? {
        var words = shellWords(command).drop(while: { $0.range(of: #"^[A-Za-z_][A-Za-z0-9_]*="#, options: .regularExpression) != nil })
        guard let program = words.popFirst() else { return nil }
        let basename = (program as NSString).lastPathComponent
        let path: String
        if basename.range(of: #"^python(?:[0-9]+(?:\.[0-9]+)*)?$"#, options: .regularExpression) != nil {
            // The interpreter may be named with simple switches before the script.
            let switches: Set<String> = ["-B", "-E", "-I", "-P", "-s", "-S", "-u"]
            guard let script = words.drop(while: { switches.contains($0) }).first, !script.hasPrefix("-") else { return nil }
            path = script
        } else if program == "pdfmd" || program == "pdfmd.py" {
            guard let found = locate([program])[program] else { return nil }
            path = found
        } else {
            path = program
        }
        let executable = URL(fileURLWithPath: path).resolvingSymlinksInPath()
        var checkout = executable.deletingLastPathComponent()
        if executable.lastPathComponent == "pdfmd", checkout.lastPathComponent == "scripts" {
            checkout.deleteLastPathComponent()
        } else if executable.lastPathComponent != "pdfmd.py" {
            return nil
        }
        let settings = checkout.appendingPathComponent("gui/mac/Sources/Settings/Settings.swift")
        guard FileManager.default.fileExists(atPath: checkout.appendingPathComponent("pdfmd.py").path),
              let source = try? String(contentsOf: settings, encoding: .utf8),
              let declaration = source.range(of: #"(?m)^let appVersion = "[0-9]+\.[0-9]+\.[0-9]+"$"#, options: .regularExpression)
        else { return nil }
        let version = String(source[declaration].split(separator: "\"")[1])
        guard newer(version, than: running) else { return nil }
        return "Newer Colophon in this checkout (\(version))."
    }

    /// What "more" shows: which pdfmd, how it was chosen, where it is, and every other one that was found.
    static func detailLines() -> [String] {
        let r = cachedResolve()
        if let failed = r.failedCommand { return ["The pdfmd command in Settings does not answer:", failed, "", "Settings, General, pdfmd command (empty = the newest found)."] }
        guard let best = r.best else { return ["No pdfmd was found on the login shell's PATH or as its alias.", "", "Name its command in Settings, General, pdfmd command."] }
        var lines = ["pdfmd \(best.version)" + (r.explicit ? "  (named in Settings)" : "  (the newest found)"), best.shown]
        if !r.others.isEmpty {
            lines.append("")
            lines.append("Also found:")
            for o in r.others { lines.append("  \(o.version)  \(o.shown)") }
        }
        lines.append("")
        lines.append(r.explicit ? "Settings, General, pdfmd command is set; empty it to use the newest found." : "Settings, General, pdfmd command names one explicitly.")
        return lines
    }

    private static func discovery(_ script: String, command: String, interactive: Bool, timeout: Double? = nil) -> String {
        let marker = "colophon-\(UUID().uuidString)"
        let out = run("print -r -- \(marker)-begin\n\(script)\nprint -r -- \(marker)-end", command: command, interactive: interactive,
                      timeout: timeout ?? Settings.number("toolDiscoveryTimeout"))
        let lines = out.split(separator: "\n", omittingEmptySubsequences: false)
        guard let start = lines.firstIndex(of: Substring(marker + "-begin")),
              let end = lines[(start + 1)...].firstIndex(of: Substring(marker + "-end")) else { return "" }
        return lines[(start + 1)..<end].joined(separator: "\n")
    }

    /// One short command of pdfmd's own, such as `--trust-file FILE DOCUMENT`: whether it did it, and what it said. Not on the main thread.
    static func tell(_ option: String, _ arguments: [String], command own: String? = nil, folder: URL? = nil, timeout: Double? = nil) -> (done: Bool, said: String) {
        guard let command = own ?? cachedResolve().best?.command else { return (false, "pdfmd was not found (name its command in Settings, General)") }
        let marker = "colophon-\(UUID().uuidString)"
        let out = run("print -r -- \(marker)-begin; eval \"$PDFMD_CMD \(option) \\\"\\$@\\\"\" 2>&1; print -r -- \"\(marker)-end $?\"", command: command, interactive: true,
                      timeout: timeout ?? Settings.number("toolDiscoveryTimeout"), arguments: arguments, folder: folder)
        guard let start = out.range(of: marker + "-begin\n"), let end = out.range(of: marker + "-end ", range: start.upperBound..<out.endIndex) else { return (false, "pdfmd did not answer") }
        let said = out[start.upperBound..<end.lowerBound].trimmingCharacters(in: .whitespacesAndNewlines)
        return (out[end.upperBound...].trimmingCharacters(in: .whitespacesAndNewlines) == "0", said)
    }

    static func run(_ script: String, command: String, interactive: Bool, timeout: Double, arguments: [String] = [], folder: URL? = nil) -> String {
        let p = Process()
        p.executableURL = URL(fileURLWithPath: "/bin/zsh")
        p.arguments = [interactive ? "-lic" : "-lc", script] + (arguments.isEmpty ? [] : ["pdfmd"] + arguments)
        var env = ProcessInfo.processInfo.environment
        env["PDFMD_CMD"] = command
        p.environment = env
        if let folder { p.currentDirectoryURL = folder }
        let pipe = Pipe()
        p.standardOutput = pipe
        p.standardError = FileHandle.nullDevice
        p.standardInput = FileHandle.nullDevice
        let lock = NSLock()
        var data = Data()
        let drained = DispatchSemaphore(value: 0)
        let ended = DispatchSemaphore(value: 0)
        pipe.fileHandleForReading.readabilityHandler = { handle in
            let chunk = handle.availableData
            if chunk.isEmpty { drained.signal(); return }
            lock.lock(); data.append(chunk); lock.unlock()
        }
        p.terminationHandler = { _ in ended.signal() }
        do { try p.run() } catch { pipe.fileHandleForReading.readabilityHandler = nil; return "" }
        let configuredGrace = Settings.number("buildStopGrace")
        let grace = configuredGrace.isFinite && configuredGrace > 0 ? configuredGrace : Settings.items.first { $0.key == "buildStopGrace" }!.value
        if ended.wait(timeout: .now() + timeout) == .timedOut, p.isRunning {
            PdfmdBuild.killTree(p.processIdentifier, grace: grace)
        }
        _ = drained.wait(timeout: .now() + grace)
        pipe.fileHandleForReading.readabilityHandler = nil
        try? pipe.fileHandleForReading.close()
        lock.lock(); let result = data; lock.unlock()
        return String(decoding: result, as: UTF8.self)
    }
}
