import Cocoa

/// Insert and Format: what one of these commands does to the text. What a command puts in stands in `gui/web/commands.json`, and `gui/web/js/insert.js` says what
/// its fields mean and does the same for the page; tests/fixtures/insert-cases.json holds the cases both run (`--smoke-insert`).
enum Insert {
    struct Command {
        let text: String?, wraps: Bool, block: Bool, lines: String?, heading: Int?, shift: Int?

        init?(_ json: [String: Any]) {
            text = json["text"] as? String
            wraps = json["wraps"] as? Bool ?? false
            block = json["block"] as? Bool ?? false
            lines = json["lines"] as? String
            heading = json["heading"] as? Int
            shift = json["shift"] as? Int
            if text == nil, lines == nil, heading == nil, shift == nil { return nil }
        }

        /// A text of its own, `¦` where the caret goes.
        init(text: String, block: Bool = false) { (self.text, wraps, self.block, lines, heading, shift) = (text, false, block, nil, nil, nil) }
        /// Shift Right (1) and Shift Left (-1), for the Tab key.
        init(shift: Int) { (text, wraps, block, lines, heading, self.shift) = (nil, false, false, nil, nil, shift) }
    }

    /// How wide a tab is, in characters, and whether Tab and Shift Right put in spaces or a tab character.
    struct Indent {
        var width = 4, spaces = true
        static var chosen: Indent { Indent(width: max(1, Settings.int("tabWidth")), spaces: Settings.flag("tabSpaces")) }
        var unit: String { spaces ? String(repeating: " ", count: width) : "\t" }

        /// How much of the white space at the start of a line is one tab wide.
        func oneTab(_ line: String) -> Int {
            var n = 0
            for c in line.utf16 {
                if n < width, c == 32 { n += 1 } else { return n < width && c == 9 ? n + 1 : n }
            }
            return n
        }

        /// How far `at` is from the start of its line, a tab character counted up to its stop.
        func column(_ text: NSString, from start: Int, to at: Int) -> Int {
            var n = 0
            for c in text.substring(with: NSRange(location: start, length: at - start)).unicodeScalars { n = c == "\t" ? n - n % width + width : n + 1 }
            return n
        }
    }

    /// What was put in, for taking it out again.
    struct Last: Equatable { let from: Int, put: String, was: String, selection: NSRange }
    struct Edit { let range: NSRange, put: String, selection: NSRange, last: Last? }

    /// `lineEnd` is the file's own: in a Windows file "\r\n", which then stays outside the lines that are read and is what comes between the lines put in.
    static func edit(_ command: Command, in text: NSString, selection: NSRange, last: Last?, lineEnd newline: String = "\n", indent: Indent = Indent()) -> Edit {
        let from = selection.location, to = NSMaxRange(selection), chosen = text.substring(with: selection)
        func length(_ s: String) -> Int { (s as NSString).length }
        func has(_ s: String, at i: Int) -> Bool { i >= 0 && i + length(s) <= text.length && text.substring(with: NSRange(location: i, length: length(s))) == s }
        func lineStart(_ i: Int) -> Int { let r = text.range(of: "\n", options: [.literal, .backwards], range: NSRange(location: 0, length: i)); return r.location == NSNotFound ? 0 : NSMaxRange(r) }
        func lineEnd(_ i: Int) -> Int { let r = text.range(of: "\n", options: .literal, range: NSRange(location: i, length: text.length - i)); return r.location == NSNotFound ? text.length : r.location - (newline == "\r\n" && r.location > i && has("\r", at: r.location - 1) ? 1 : 0) }
        func blank(_ a: Int, _ b: Int) -> Bool { text.substring(with: NSRange(location: a, length: b - a)).trimmingCharacters(in: .whitespacesAndNewlines).isEmpty }

        if let level = command.heading {
            let start = lineStart(from), end = lineEnd(from), line = text.substring(with: NSRange(location: start, length: end - start))
            let plain = line.replacingOccurrences(of: #"^#{1,6}\s+"#, with: "", options: .regularExpression)
            let put = (level > 0 ? String(repeating: "#", count: level) + " " : "") + plain
            return Edit(range: NSRange(location: start, length: end - start), put: put, selection: NSRange(location: start + length(put), length: 0), last: nil)
        }
        if let mark = command.lines {
            let start = lineStart(from), end = lineEnd(to > from && has("\n", at: to - 1) ? to - 1 : to)
            let lines = text.substring(with: NSRange(location: start, length: end - start)).components(separatedBy: "\n")
            func full(_ l: String) -> Bool { !l.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty }
            let filled = lines.filter(full), off = !filled.isEmpty && filled.allSatisfy { $0.hasPrefix(mark) }
            let put = lines.map { l -> String in
                if off { return l.hasPrefix(mark) ? String(l.dropFirst(mark.count)) : l }
                return (full(l) || lines.count == 1) && !l.hasPrefix(mark) ? mark + l : l
            }.joined(separator: "\n")
            let caret = max(start, from + length(put) - (end - start))
            return Edit(range: NSRange(location: start, length: end - start), put: put,
                        selection: from == to ? NSRange(location: caret, length: 0) : NSRange(location: start, length: length(put)), last: nil)
        }
        if let shift = command.shift {
            let start = lineStart(from), end = lineEnd(to > from && has("\n", at: to - 1) ? to - 1 : to)
            let lines = text.substring(with: NSRange(location: start, length: end - start)).components(separatedBy: "\n")
            let put = lines.map { l -> String in
                if shift < 0 { return (l as NSString).substring(from: indent.oneTab(l)) }
                return l.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty && lines.count > 1 ? l : indent.unit + l
            }
            let all = put.joined(separator: "\n"), more = length(all) - (end - start), first = start + length(all) - length(put.last!)       // where the last line starts now
            let left = from == start && to > from ? start : max(start, from + length(put[0]) - length(lines[0]))
            let right = from == to ? left : max(left, first, to + more)
            return Edit(range: NSRange(location: start, length: end - start), put: all, selection: NSRange(location: left, length: right - left), last: nil)
        }
        if let last, has(last.put, at: last.from), from >= last.from, to <= last.from + length(last.put) {
            return Edit(range: NSRange(location: last.from, length: length(last.put)), put: last.was,
                        selection: NSRange(location: last.from + last.selection.location, length: last.selection.length), last: nil)
        }
        let sides = (command.text ?? "").replacingOccurrences(of: "\n", with: newline).components(separatedBy: "¦"), pre = sides[0], post = sides.count > 1 ? sides[1] : ""
        if command.wraps {
            var around = has(pre, at: from - length(pre)) && has(post, at: to)
            if !pre.isEmpty, pre.allSatisfy({ $0 == "*" }) {        // stars: **x** is bold, *x* italic, ***x*** both, so the run of stars around the selection decides
                var l = 0, r = 0
                while has("*", at: from - 1 - l) { l += 1 }
                while has("*", at: to + r) { r += 1 }
                around = pre.count == 2 ? min(l, r) >= 2 : min(l, r) % 2 == 1
            }
            if around {
                let start = from - length(pre)
                return Edit(range: NSRange(location: start, length: to + length(post) - start), put: chosen, selection: NSRange(location: start, length: selection.length), last: nil)
            }
            if selection.length >= length(pre) + length(post), chosen.hasPrefix(pre), chosen.hasSuffix(post) {         // the marks are selected too
                let inner = (chosen as NSString).substring(with: NSRange(location: length(pre), length: selection.length - length(pre) - length(post)))
                return Edit(range: selection, put: inner, selection: NSRange(location: from, length: length(inner)), last: nil)
            }
        }
        let takes = command.wraps || post.contains("§"), start = takes ? from : to       // one that has no place for the selected text goes after it
        var above = "", below = ""
        if command.block {
            let first = lineStart(start), end = lineEnd(to)
            if !blank(first, start) { above = newline + newline } else if first > 0, !blank(lineStart(first - 1), first - 1) { above = newline }
            let next = end + length(newline)
            if !blank(to, end) { below = newline + newline } else if next < text.length, !blank(next, lineEnd(next)) { below = newline }
        }
        let put = above + pre + (command.wraps ? chosen : "") + post.replacingOccurrences(of: "§", with: chosen) + below, caret = start + length(above) + length(pre)
        return Edit(range: NSRange(location: start, length: to - start), put: put, selection: NSRange(location: caret, length: command.wraps ? selection.length : 0),
                    last: Last(from: start, put: put, was: takes ? chosen : "", selection: NSRange(location: 0, length: takes ? selection.length : 0)))
    }

    /// The keys that know of tabs: Tab goes to the next stop, or moves the lines when more than one is selected; Shift+Tab moves them back; Backspace among the spaces that
    /// start a line goes to the stop before. Nil: the key does what it does everywhere.
    static func key(_ name: String, in text: NSString, selection: NSRange, lineEnd: String = "\n", indent: Indent) -> Edit? {
        let from = selection.location, lines = text.range(of: "\n", options: .literal, range: selection).location != NSNotFound
        if name == "Shift+Tab" || name == "Tab" && lines { return edit(Command(shift: name == "Tab" ? 1 : -1), in: text, selection: selection, last: nil, lineEnd: lineEnd, indent: indent) }
        let r = text.range(of: "\n", options: [.literal, .backwards], range: NSRange(location: 0, length: from)), start = r.location == NSNotFound ? 0 : NSMaxRange(r)
        if name == "Tab" {
            let put = indent.spaces ? String(repeating: " ", count: indent.width - indent.column(text, from: start, to: from) % indent.width) : "\t"
            return Edit(range: selection, put: put, selection: NSRange(location: from + (put as NSString).length, length: 0), last: nil)
        }
        guard name == "Backspace", selection.length == 0, indent.spaces else { return nil }
        var spaces = 0
        for i in stride(from: from - 1, through: start, by: -1) {
            let c = text.character(at: i)
            guard c == 32 || c == 9 else { return nil }
            if c == 32, spaces == from - 1 - i { spaces += 1 }
        }
        let stop = indent.column(text, from: start, to: from) % indent.width, n = min(spaces, stop == 0 ? indent.width : stop)
        return n < 2 ? nil : Edit(range: NSRange(location: from - n, length: n), put: "", selection: NSRange(location: from - n, length: 0), last: nil)
    }
}
