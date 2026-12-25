import Foundation

/// A file that another program changed: three texts, line by line. `base` is the text as it was last loaded or saved, `mine` the text in the window, `disk` the text in the file now.
/// Lines that only the file has changed are taken and marked, lines that only the window has changed stay, and where both changed the same lines the window's stay and the file's are
/// kept with the mark. `gui/web/js/merge.js` does the same for the page, step by step; tests/fixtures/merge-cases.json holds the cases both run (`--smoke-merge`).
enum Merge {
    /// The largest table of lines against lines for a stretch without a line that occurs once; a larger one counts as changed as a whole. For speed only.
    private static let table = 4_000_000

    /// Lines from..to (without `to`) of the text. `taken`: the program's lines stand there and `old` is what stood there before; `both`: the window's lines stand there, `theirs` are the file's.
    struct Mark: Equatable {
        enum Kind: String { case taken, both }
        var kind: Kind, from: Int, to: Int, old: [String], theirs: [String] = []
    }
    struct Edit: Equatable { let range: NSRange, put: String }
    struct Result {
        let text: String
        /// In characters of `mine`, rising: they make `text` of it, and what they do not touch keeps its place.
        let edits: [Edit]
        let marks: [Mark]
        /// How much of the file is new, in per cent of its lines.
        let share: Int

        /// Only what is marked: the text has the changes already.
        var marksOnly: Result { Result(text: text, edits: [], marks: marks, share: share) }
    }

    /// Lines as numbers, equal ones the same: compared by their UTF-16 units. A String's `==` takes two ways of writing an accent for one, the page does not.
    private final class Names {
        private var known: [UInt64: [Int]] = [:]
        private var lines: [ContiguousArray<UInt16>] = []

        func number(_ line: UnsafeBufferPointer<UInt16>) -> Int {
            var hash: UInt64 = 0xcbf2_9ce4_8422_2325
            for unit in line { hash = (hash ^ UInt64(unit)) &* 0x100_0000_01b3 }
            for n in known[hash] ?? [] where lines[n].count == line.count && lines[n].elementsEqual(line) { return n }
            lines.append(ContiguousArray(line))
            known[hash, default: []].append(lines.count - 1)
            return lines.count - 1
        }
        func number(_ line: String) -> Int { Array(line.utf16).withUnsafeBufferPointer(number) }
        func line(_ n: Int) -> String { lines[n].withUnsafeBufferPointer { String(utf16CodeUnits: $0.baseAddress ?? UnsafePointer(bitPattern: 2)!, count: $0.count) } }
        func lines(_ list: [Int]) -> [String] { list.map(line) }
    }

    /// A text as lines without their ends: each as a number (`key`), where it starts, how long its end is, and the line end most have (nil = there is only one line).
    private struct Read {
        var starts: [Int] = [], ends: [Int] = [], key: [Int] = [], end: String?, size: Int

        init(_ text: NSString, _ names: Names) {
            size = text.length
            let all = UnsafeMutableBufferPointer<UInt16>.allocate(capacity: max(1, size))
            defer { all.deallocate() }
            text.getCharacters(all.baseAddress!, range: NSRange(location: 0, length: size))
            var from = 0, i = 0, windows = 0, old = 0
            while true {
                while i < size, all[i] != 10, all[i] != 13 { i += 1 }
                let n = i == size ? 0 : all[i] == 13 && i + 1 < size && all[i + 1] == 10 ? 2 : 1
                if n == 2 { windows += 1 } else if n == 1, all[i] == 13 { old += 1 }
                starts.append(from); ends.append(n); key.append(names.number(UnsafeBufferPointer(rebasing: all[from..<i])))
                if n == 0 { break }
                i += n; from = i
            }
            let last = key.count - 1
            end = last == 0 ? nil : windows * 2 > last ? "\r\n" : old * 2 > last ? "\r" : "\n"
        }
    }

    private struct Run { var i: Int, j: Int, n: Int }

    /// Stretches of equal lines of a and b, rising: what is equal at both ends, then the lines that occur once on either side in their longest rising order, and so on between them.
    private static func same(_ a: [Int], _ b: [Int]) -> [Run] {
        var out: [Run] = []
        func add(_ i: Int, _ j: Int, _ n: Int) {
            if let l = out.last, l.i + l.n == i, l.j + l.n == j { out[out.count - 1].n += n } else if n > 0 { out.append(Run(i: i, j: j, n: n)) }
        }
        func once(_ a0: Int, _ a1: Int, _ b0: Int, _ b1: Int) -> [(Int, Int)] {
            var seen: [Int: (inA: Int, i: Int, inB: Int, j: Int)] = [:]
            for i in a0..<a1 { if seen[a[i]] != nil { seen[a[i]]!.inA += 1 } else { seen[a[i]] = (1, i, 0, 0) } }
            for j in b0..<b1 where seen[b[j]] != nil { seen[b[j]]!.inB += 1; seen[b[j]]!.j = j }
            let pairs = seen.values.filter { $0.inA == 1 && $0.inB == 1 }.map { ($0.i, $0.j) }.sorted { $0.0 < $1.0 }
            var tops: [Int] = [], before = [Int](repeating: -1, count: pairs.count)
            for (n, p) in pairs.enumerated() {
                var lo = 0, hi = tops.count
                while lo < hi { let m = (lo + hi) / 2; if pairs[tops[m]].1 < p.1 { lo = m + 1 } else { hi = m } }
                if lo > 0 { before[n] = tops[lo - 1] }
                if lo < tops.count { tops[lo] = n } else { tops.append(n) }
            }
            var line: [(Int, Int)] = [], n = tops.last ?? -1
            while n >= 0 { line.append(pairs[n]); n = before[n] }
            return line.reversed()
        }
        func whole(_ a0: Int, _ a1: Int, _ b0: Int, _ b1: Int) {
            let w = b1 - b0 + 1
            var t = [Int32](repeating: 0, count: (a1 - a0 + 1) * w)
            for i in stride(from: a1 - a0 - 1, through: 0, by: -1) {
                for j in stride(from: b1 - b0 - 1, through: 0, by: -1) {
                    t[i * w + j] = a[a0 + i] == b[b0 + j] ? t[(i + 1) * w + j + 1] + 1 : max(t[(i + 1) * w + j], t[i * w + j + 1])
                }
            }
            var i = 0, j = 0
            while i < a1 - a0, j < b1 - b0 {
                if a[a0 + i] == b[b0 + j] { add(a0 + i, b0 + j, 1); i += 1; j += 1 } else if t[(i + 1) * w + j] >= t[i * w + j + 1] { i += 1 } else { j += 1 }
            }
        }
        func go(_ from: Int, _ to: Int, _ at: Int, _ end: Int) {
            var a0 = from, a1 = to, b0 = at, b1 = end, n = 0, m = 0
            while a0 + n < a1, b0 + n < b1, a[a0 + n] == b[b0 + n] { n += 1 }
            add(a0, b0, n); a0 += n; b0 += n
            while a1 - m > a0, b1 - m > b0, a[a1 - m - 1] == b[b1 - m - 1] { m += 1 }
            a1 -= m; b1 -= m
            if a0 < a1, b0 < b1 {
                let anchors = once(a0, a1, b0, b1)
                if !anchors.isEmpty {
                    var x = a0, y = b0
                    for (i, j) in anchors { go(x, i, y, j); add(i, j, 1); x = i + 1; y = j + 1 }
                    go(x, a1, y, b1)
                } else if (a1 - a0) * (b1 - b0) <= table { whole(a0, a1, b0, b1) }
            }
            add(a1, b1, m)
        }
        go(0, a.count, 0, b.count)
        return out
    }

    /// Lines from..to of the one stand for lines at..end of the other. `marks`: the places in it that wait for the user's answer.
    private struct Hunk { var from: Int, to: Int, at: Int, end: Int, theirs = false, marks: [Int] = [] }
    private static func gaps(_ runs: [Run], _ a: Int, _ b: Int, theirs: Bool) -> [Hunk] {
        var out: [Hunk] = [], i = 0, j = 0
        for r in runs + [Run(i: a, j: b, n: 0)] {
            if r.i > i || r.j > j { out.append(Hunk(from: i, to: r.i, at: j, end: r.j, theirs: theirs)) }
            i = r.i + r.n; j = r.j + r.n
        }
        return out
    }
    /// Two changes of the same lines. New lines at the edge of changed ones are not: they stand before or after them.
    private static func meet(_ h: (Int, Int), _ g: (Int, Int)) -> Bool {
        if h.0 == h.1, g.0 == g.1 { return h.0 == g.0 }
        if h.0 == h.1 { return g.0 < h.0 && h.0 < g.1 }
        if g.0 == g.1 { return h.0 < g.0 && g.0 < h.1 }
        return max(h.0, g.0) < min(h.1, g.1)
    }

    /// Lines from..to of `mine` that the program's lines take the place of.
    private struct Taken { var from: Int, to: Int, put: [Int] }
    /// Lines from..to of `mine` that both changed; the new text is `ahead` lines ahead of `mine` there. `was`: the mark (its place in the list) that was there already.
    private struct Both { let from: Int, to: Int, old: [Int], theirs: [Int], ahead: Int, was: Int? }

    /// `marks` = those that are still in the window, with their lines in `mine`: several saves in a row are one change in each place, and one that is taken back leaves no mark.
    static func merge(base: String, mine: String, disk: String, marks: [Mark] = []) -> Result {
        let names = Names(), untouched = (base as NSString).isEqual(to: mine)
        let b = Read(base as NSString, names), m = untouched ? b : Read(mine as NSString, names), d = Read(disk as NSString, names)
        let end = (d.end != nil && d.end != b.end ? d.end : m.end ?? d.end ?? b.end) ?? "\n"
        let kept = same(b.key, d.key), theirs = gaps(kept, b.key.count, d.key.count, theirs: true)
        let ours = waiting(untouched ? [] : gaps(same(b.key, m.key), b.key.count, m.key.count, theirs: false), marks)
        let most = max(b.key.count, d.key.count), share = 100 * (most - kept.reduce(0) { $0 + $1.n }) / most

        // changes that meet are one group; a group stands for lines from..to of the base, and of `mine` and `disk`
        var groups: [[Hunk]] = []
        let all = (ours + theirs).enumerated().sorted { ($0.element.from, $0.element.to, $0.offset) < ($1.element.from, $1.element.to, $1.offset) }.map(\.element)
        for h in all {
            if let g = groups.last, g.contains(where: { $0.theirs != h.theirs && meet(($0.from, $0.to), (h.from, h.to)) }) { groups[groups.count - 1].append(h) } else { groups.append([h]) }
        }
        var moved = 0, ahead = 0        // how far `mine` is ahead of the base before this group, and the new text of `mine`
        var taken: [Taken] = [], both: [Both] = []
        for g in groups {
            let from = g.map(\.from).min()!, to = g.map(\.to).max()!, mineHas = g.filter { !$0.theirs }, diskHas = g.filter(\.theirs), at = from + moved
            moved += mineHas.reduce(0) { $0 + ($1.end - $1.at) - ($1.to - $1.from) }
            let until = to + moved
            guard let first = diskHas.first, let last = diskHas.last else {
                for n in mineHas.flatMap(\.marks) { both.append(Both(from: marks[n].from, to: marks[n].to, old: marks[n].old.map(names.number), theirs: marks[n].theirs.map(names.number), ahead: ahead, was: n)) }
                continue
            }
            let lines = Array(d.key[(first.at - (first.from - from))..<(last.end + (to - last.to))])
            if mineHas.isEmpty { taken.append(Taken(from: at, to: until, put: lines)); ahead += lines.count - (to - from) }
            else if Array(m.key[at..<until]) != lines { both.append(Both(from: at, to: until, old: Array(b.key[from..<to]), theirs: lines, ahead: ahead, was: nil)) }
        }
        var lines = swap(m.key, taken)
        if lines.isEmpty { lines = [names.number("")] }
        let (text, edits) = write(mine as NSString, m, disk, end, taken, lines, untouched && both.isEmpty, names)
        return Result(text: text, edits: edits, marks: join(m, lines, both, marks, names), share: share)
    }

    /// A place that waits for the user's answer counts as changed in the window, also when its lines were saved since: what the program writes there next is not taken without a word.
    private static func waiting(_ hunks: [Hunk], _ marks: [Mark]) -> [Hunk] {
        var ours = hunks
        for (n, m) in marks.enumerated() where m.kind == .both {
            let near = ours.filter { $0.at <= m.to && m.from <= $0.end }, before = ours.last { $0.end < m.from }
            let at = near.reduce(m.from) { min($0, $1.at) }, end = near.reduce(m.to) { max($0, $1.end) }, off = near.first.map { $0.at - $0.from } ?? before.map { $0.end - $0.to } ?? 0
            let place = Hunk(from: at - off, to: end - (near.last.map { $0.end - $0.to } ?? off), at: at, end: end, marks: near.flatMap(\.marks) + [n])
            ours = ours.filter { !($0.at <= m.to && m.from <= $0.end) } + [place]
            ours.sort { ($0.at, $0.end) < ($1.at, $1.end) }
        }
        return ours
    }

    /// The lines with others in the places of `list`.
    private static func swap(_ lines: [Int], _ list: [Taken]) -> [Int] {
        var all: [Int] = [], at = 0
        for i in list { all += lines[at..<i.from]; all += i.put; at = i.to }
        return all + lines[at...]
    }

    /// What puts `put` in the place of lines from..to of a text. Where the last line goes or something comes after it, the line break before it goes or comes with it.
    private static func edit(_ from: Int, _ to: Int, _ put: [String], _ m: Read, _ end: String) -> Edit {
        let count = m.key.count
        if to < count { return Edit(range: NSRange(location: m.starts[from], length: m.starts[to] - m.starts[from]), put: put.map { $0 + end }.joined()) }
        if from == 0 { return Edit(range: NSRange(location: 0, length: m.size), put: put.joined(separator: end)) }
        let at = from < count ? m.starts[from] - m.ends[from - 1] : m.size
        return Edit(range: NSRange(location: at, length: m.size - at), put: put.map { end + $0 }.joined())
    }
    static func edit(_ from: Int, _ to: Int, put: [String], in text: NSString) -> Edit {
        let m = Read(text, Names())
        return edit(from, to, put, m, m.end ?? "\n")
    }
    /// The edits that put the old lines of these marks back.
    static func putBack(_ marks: [Mark], in text: String) -> [Edit] {
        let names = Names(), m = Read(text as NSString, names), taken = marks.map { Taken(from: $0.from, to: $0.to, put: $0.old.map(names.number)) }
        return write(text as NSString, m, "", m.end ?? "\n", taken, swap(m.key, taken), false, names).1
    }
    /// Where each line of a text starts, as lines are counted here.
    static func starts(_ text: NSString) -> [Int] { Read(text, Names()).starts }

    /// The new text and the edits that lead to it. The window's own line ends stay, unless the program changed those of the whole file.
    private static func write(_ mine: NSString, _ m: Read, _ disk: String, _ end: String, _ taken: [Taken], _ lines: [Int], _ untouched: Bool, _ names: Names) -> (String, [Edit]) {
        var places: [Taken] = []
        for n in taken {            // two that touch (the window took out what stood between them) are one edit: at the end of the text they would both take the same line break
            if let p = places.last, p.to == n.from { places[places.count - 1].to = n.to; places[places.count - 1].put += n.put } else { places.append(n) }
        }
        let edits = places.map { edit($0.from, $0.to, names.lines($0.put), m, end) }
        let text = NSMutableString()
        var at = 0
        for e in edits { text.append(mine.substring(with: NSRange(location: at, length: e.range.location - at))); text.append(e.put); at = NSMaxRange(e.range) }
        text.append(mine.substring(from: at))
        // the program changed the line ends of the whole file, or a \r and a \n that came together would read as one
        let whole = untouched ? disk : m.end != nil && end != m.end || Read(text, names).key != lines ? names.lines(lines).joined(separator: end) : nil
        if let whole, !text.isEqual(to: whole) { return (whole, [Edit(range: NSRange(location: 0, length: m.size), put: whole)]) }
        return (text as String, edits)
    }

    /// The marks of the new text. What the program changed is the difference to the window's text as it would be without the program's changes (the old marks put back), so a change that
    /// was taken back is none. The places that both changed divide the text: no taken lines reach across one.
    private static func join(_ m: Read, _ lines: [Int], _ both: [Both], _ marks: [Mark], _ names: Names) -> [Mark] {
        enum Item { case taken(Int, Int, [Int]), both(Both); var span: (Int, Int) { switch self { case .taken(let f, let t, _): return (f, t); case .both(let b): return (b.from, b.to) } } }
        let fresh = both.filter { $0.was == nil }
        var items: [Item] = marks.enumerated().compactMap { n, mark in
            if mark.kind == .both { return both.first { $0.was == n }.map(Item.both) }
            return fresh.contains { meet((mark.from, mark.to), ($0.from, $0.to)) } ? nil : .taken(mark.from, mark.to, mark.old.map(names.number))
        } + fresh.map(Item.both)
        items = items.enumerated().sorted { ($0.element.span.0, $0.element.span.1, $0.offset) < ($1.element.span.0, $1.element.span.1, $1.offset) }.map(\.element)

        var out: [Mark] = [], old: [Int] = [], at = 0, start = 0
        func taken(_ until: Int) {
            let now = Array(lines[start..<until])
            for h in gaps(same(old, now), old.count, now.count, theirs: true) { out.append(Mark(kind: .taken, from: start + h.at, to: start + h.end, old: names.lines(Array(old[h.from..<h.to])))) }
        }
        for i in items {
            old += m.key[at..<i.span.0]; at = i.span.1
            switch i {
            case .taken(_, _, let was): old += was
            case .both(let b):
                taken(b.from + b.ahead)
                out.append(Mark(kind: .both, from: b.from + b.ahead, to: b.to + b.ahead, old: names.lines(b.old), theirs: names.lines(b.theirs)))
                old = []; start = b.to + b.ahead
            }
        }
        old += m.key[at...]
        taken(lines.count)
        return out
    }
}
