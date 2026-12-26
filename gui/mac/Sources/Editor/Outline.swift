import Foundation

/// The headings of a text. The rule is the server's (`headings` in lib/pdfmd_serve/core.py) and the page's (gui/web/js/outline.js); the cases all three
/// run are tests/fixtures/outline-cases.json (`--smoke-sidebar`). Worked out here because it follows the typing: the text is not on disk yet.
enum Outline {
    struct Heading: Equatable {
        let level: Int
        let title: String
        let line: Int           // 1 = the first
        let location: Int       // where the line starts, in UTF-16 units
    }

    /// Reads the text once, line by line, and looks closer only at a line that starts with a sign that matters: 10 MB are read in a fraction of a second.
    static func headings(_ text: String) -> [Heading] {
        var out: [Heading] = []
        let units = Array(text.utf16), count = units.count
        let lf: UInt16 = 10, cr: UInt16 = 13, space: UInt16 = 32, tab: UInt16 = 9, hash: UInt16 = 35, tick: UInt16 = 96, tilde: UInt16 = 126
        func isSpace(_ u: UInt16) -> Bool { u == space || u == tab || u == cr }
        /// The end of the line that starts at `i`, without its line end.
        func end(_ i: Int) -> Int { var e = i; while e < count, units[e] != lf { e += 1 }; return e }
        func trimmed(_ from: Int, _ to: Int) -> ArraySlice<UInt16> { var e = to; while e > from, isSpace(units[e - 1]) { e -= 1 }; return units[from..<e] }

        var start = 0, line = 1
        let rule = Array("---".utf16), dots = Array("...".utf16)
        var top = 0, above = 0                           // blank lines may stand above the front matter
        while top < count, units[top..<end(top)].allSatisfy({ isSpace($0) || $0 == 0xA0 }) { top = end(top) + 1; above += 1 }
        let below = top < count ? end(top) + 1 : count
        // front matter: up to the line that closes it, if one does; with a blank line right below, `---` is a horizontal rule
        if top < count, trimmed(top, end(top)).elementsEqual(rule), below < count, !trimmed(below, end(below)).isEmpty {
            var i = below, n = above + 2
            while i < count {
                let e = end(i), t = trimmed(i, e)
                if t.elementsEqual(rule) || t.elementsEqual(dots) { start = e + 1; line = n + 1; break }
                i = e + 1; n += 1
            }
        }
        var fence: UInt16?
        while start < count {
            let e = end(start)
            var p = start
            while p < e, p - start < 3, isSpace(units[p]) { p += 1 }
            if p < e {
                let sign = units[p]
                var run = p
                while run < e, units[run] == sign { run += 1 }
                if sign == tick || sign == tilde, run - p >= 3 {
                    if fence == nil { fence = sign } else if fence == sign { fence = nil }
                } else if sign == hash, fence == nil, run - p <= 6, run < e, isSpace(units[run]) {
                    var from = run
                    while from < e, isSpace(units[from]) { from += 1 }
                    var to = trimmed(from, e).endIndex, back = to
                    while back > from, units[back - 1] == hash { back -= 1 }           // closing signs, when a space stands before them
                    if back < to, back > from, isSpace(units[back - 1]) { to = trimmed(from, back).endIndex }
                    out.append(Heading(level: run - p, title: String(decoding: units[from..<max(from, to)], as: UTF16.self), line: line, location: start))
                }
            }
            start = e + 1
            line += 1
        }
        return out
    }

    /// The heading a place in the text is under: the last one that starts at or before it.
    static func current(_ headings: [Heading], at location: Int) -> Int? {
        var low = 0, high = headings.count
        while low < high { let mid = (low + high) / 2; if headings[mid].location <= location { low = mid + 1 } else { high = mid } }
        return low == 0 ? nil : low - 1
    }
}
