import Foundation

/// Find and Replace: what is found, and what stands in its place. The page has the same rules in js/find.js; tests/fixtures/find-cases.json holds the cases both
/// run. Plain text is looked for as it was typed; a regular expression is the system's (ICU), with ^ and $ at every line. A text is looked at as if all its lines
/// ended in a line feed, as the page's are, and the places are those of the text itself.
struct Find: Equatable {
    var text = "", regex = false, matchCase = false, word = false

    /// A match: where it is in the text, and what the engine found in the `Sheet`.
    struct Hit { let range: NSRange, match: NSTextCheckingResult }

    /// A text with plain line ends, and which of them stood for two characters.
    struct Sheet {
        let text: NSString
        private var two: [Int] = []      // the places (here) of the line feeds that were CRLF

        init(_ s: NSString) {
            guard s.range(of: "\r", options: .literal).location != NSNotFound else { text = s; return }
            var units = [unichar](repeating: 0, count: s.length), n = 0, i = 0
            s.getCharacters(&units)
            while i < units.count {
                if units[i] == 13 {
                    if i + 1 < units.count, units[i + 1] == 10 { two.append(n); i += 1 }
                    units[n] = 10
                } else { units[n] = units[i] }
                n += 1; i += 1
            }
            text = NSString(characters: units, length: n)
        }
        /// How many line feeds before a place stood for two characters.
        private func more(_ at: Int) -> Int {
            var a = 0, b = two.count
            while a < b { let m = (a + b) / 2; if two[m] < at { a = m + 1 } else { b = m } }
            return a
        }
        /// A place here as one of the text itself.
        func there(_ r: NSRange) -> NSRange {
            guard !two.isEmpty else { return r }
            let a = r.location + more(r.location), b = NSMaxRange(r) + more(NSMaxRange(r))
            return NSRange(location: a, length: b - a)
        }
        /// A place of the text itself as one here.
        func here(_ at: Int) -> Int {
            guard !two.isEmpty else { return at }
            var a = 0, b = two.count
            while a < b { let m = (a + b) / 2; if two[m] + m < at { a = m + 1 } else { b = m } }
            return at - a
        }
    }

    /// The expression to look for, nil when there is nothing to look for; throws what is wrong with it.
    func compiled() throws -> NSRegularExpression? {
        guard !text.isEmpty else { return nil }
        let own = text.replacingOccurrences(of: "\r\n", with: "\n")
        return try NSRegularExpression(pattern: regex ? own : NSRegularExpression.escapedPattern(for: own), options: matchCase ? [.anchorsMatchLines] : [.anchorsMatchLines, .caseInsensitive])
    }

    /// Every match from a place of the sheet on; `most` = how many at most (0 = all). `stop` is asked now and then, during a long match too: true ends the search.
    func all(in sheet: Sheet, from start: Int = 0, most: Int = 0, stop: (() -> Bool)? = nil) throws -> [Hit] {
        guard let re = try compiled() else { return [] }
        let s = sheet.text
        var out: [Hit] = [], from = start
        var options: NSRegularExpression.MatchingOptions = [.withTransparentBounds, .withoutAnchoringBounds]
        if stop != nil { options.insert(.reportProgress) }
        while from <= s.length {
            var again: Int?
            re.enumerateMatches(in: s as String, options: options, range: NSRange(location: from, length: s.length - from)) { m, _, end in
                if stop?() == true { end.pointee = true; return }
                guard let m else { return }
                if word, !whole(s, m.range) {
                    if m.range.length > 0 { again = m.range.location + step(s, m.range.location); end.pointee = true }      // a match may begin inside this one
                    return
                }
                out.append(Hit(range: sheet.there(m.range), match: m))
                if most > 0, out.count >= most { end.pointee = true }
            }
            guard let next = again else { break }
            from = next
        }
        return out
    }

    private func step(_ s: NSString, _ i: Int) -> Int { i + 1 < s.length && UTF16.isLeadSurrogate(s.character(at: i)) && UTF16.isTrailSurrogate(s.character(at: i + 1)) ? 2 : 1 }
    private static let letters = CharacterSet.alphanumerics
    /// Whether a letter stands at a place, or right before it.
    private func letter(_ s: NSString, at i: Int) -> Bool {
        guard i >= 0, i < s.length else { return false }
        return s.substring(with: NSRange(location: i, length: step(s, i))).unicodeScalars.first.map(Self.letters.contains) ?? false
    }
    private func letter(_ s: NSString, before i: Int) -> Bool { letter(s, at: i > 1 && UTF16.isTrailSurrogate(s.character(at: i - 1)) ? i - 2 : i - 1) }
    /// A whole word: where the match begins or ends with a letter, none stands beside it (so C++ is one too).
    private func whole(_ s: NSString, _ r: NSRange) -> Bool {
        r.length == 0 || !(letter(s, at: r.location) && letter(s, before: r.location) || letter(s, before: NSMaxRange(r)) && letter(s, at: NSMaxRange(r)))
    }

    /// What stands in the place of a match, with the text's own line end. In a regular expression $1 to $99 and ${name} are its groups, $0 or $& the whole of it,
    /// \n a line end, \t a tab, \\ and \$ the signs themselves.
    struct Put {
        private enum Part { case text(String), group(Int), name(String) }
        private var parts: [Part] = []
        private let lineEnd: String

        init(_ by: String, for find: Find, groups: Int, lineEnd: String) {
            self.lineEnd = lineEnd
            let by = by.replacingOccurrences(of: "\r\n", with: "\n") as NSString
            guard find.regex else { parts = [.text(own(by as String))]; return }
            let names = Set(Self.matches(#"\(\?<([A-Za-z][A-Za-z0-9]*)>"#, find.text as NSString).compactMap { $0[1] })
            var at = 0
            func plain(_ s: String) { parts.append(.text(own(s))) }
            let signs = try! NSRegularExpression(pattern: #"\\([\s\S])|\$(?:(\d{1,2})|(&)|\{([^}]*)\})"#)
            for sign in signs.matches(in: by as String, range: NSRange(location: 0, length: by.length)) {
                func part(_ i: Int) -> String? { sign.range(at: i).location == NSNotFound ? nil : by.substring(with: sign.range(at: i)) }
                plain(by.substring(with: NSRange(location: at, length: sign.range.location - at)))
                at = NSMaxRange(sign.range)
                let typed = by.substring(with: sign.range)
                if let c = part(1) { plain(["n": "\n", "t": "\t"][c] ?? c) } else if part(3) != nil { parts.append(.group(0)) } else if let name = part(4) {
                    if names.contains(name) { parts.append(.name(name)) } else { plain(typed) }
                } else if let digits = part(2), let n = Int(digits), let first = digits.first.flatMap({ Int(String($0)) }) {
                    if n <= groups { parts.append(.group(n)) } else if digits.count == 2, first <= groups { parts.append(.group(first)); plain(String(digits.last!)) } else { plain(typed) }
                }
            }
            plain(by.substring(from: at))
        }
        private func own(_ s: String) -> String { lineEnd == "\n" ? s : s.replacingOccurrences(of: "\n", with: lineEnd) }
        private static func matches(_ pattern: String, _ s: NSString) -> [[String?]] {
            try! NSRegularExpression(pattern: pattern).matches(in: s as String, range: NSRange(location: 0, length: s.length)).map { m in (0..<m.numberOfRanges).map { m.range(at: $0).location == NSNotFound ? nil : s.substring(with: m.range(at: $0)) } }
        }
        func text(_ m: NSTextCheckingResult, in s: NSString) -> String {
            parts.map { part in
                switch part {
                case .text(let t): return t
                case .group(let i): return m.range(at: i).location == NSNotFound ? "" : own(s.substring(with: m.range(at: i)))
                case .name(let n): let r = m.range(withName: n); return r.location == NSNotFound ? "" : own(s.substring(with: r))
                }
            }.joined()
        }
    }
    func put(_ by: String, lineEnd: String = "\n") throws -> Put { Put(by, for: self, groups: try compiled()?.numberOfCaptureGroups ?? 0, lineEnd: lineEnd) }
}
