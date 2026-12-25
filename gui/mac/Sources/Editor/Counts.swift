import Foundation

/// What the status bar counts in a text. The page has the same rules in js/counts.js; tests/fixtures/count-cases.json holds the cases both run.
/// A word is a run without white space that has a letter or a digit, so # and --- are none; a character is what a person sees as one (an emoji, a letter with
/// its accent, a line end). It is a count that goes on, piece by piece, so that a big text never makes a key wait.
struct Counts {
    private(set) var breaks = 0, words = 0, characters = 0
    private(set) var lf = 0, crlf = 0, cr = 0       // the line ends of each kind
    private var inWord = false

    private static let space: UInt8 = 1, word: UInt8 = 2, joins: UInt8 = 4, sign: UInt8 = 8     // joins: may be one character with its neighbours; sign: such a one that always belongs to the letter before it
    private static let kinds: [UInt8] = {
        var kinds = [UInt8](repeating: 0, count: 65536)
        let spaces: [ClosedRange<Int>] = [9...13, 32...32, 0x85...0x85, 0xa0...0xa0, 0x1680...0x1680, 0x2000...0x200a, 0x2028...0x2029, 0x202f...0x202f, 0x205f...0x205f, 0x3000...0x3000]
        let linkers: Set<Int> = [0x94d, 0x9cd, 0xacd, 0xb4d, 0xc4d, 0xd4d]                       // joins the next letter too; the ranges below hold signs that stand alone
        let parts: Set<Int> = Set([0xe33, 0xeb3, 0xff9e, 0xff9f]).union(0x1100...0x11ff).union(0xa960...0xa97f).union(0xd7b0...0xd7ff)
        for c in 0..<65536 {
            guard let scalar = Unicode.Scalar(UInt32(c)) else { kinds[c] = joins | (c < 0xdc00 && c != 0xd834 && !(0xd83c...0xd83e).contains(c) ? word : 0); continue }     // musical signs, emoji
            let of = scalar.properties.generalCategory
            switch of {
            case .uppercaseLetter, .lowercaseLetter, .titlecaseLetter, .modifierLetter, .otherLetter, .decimalNumber, .letterNumber, .otherNumber: kinds[c] = word
            default: break
            }
            let mark = of == .nonspacingMark || of == .spacingMark || of == .enclosingMark
            if c >= 0x300, mark || of == .format || scalar.properties.isEmoji || parts.contains(c) || (0x2190...0x2bff).contains(c) { kinds[c] |= joins }
            if mark, !linkers.contains(c), !(0x1000...0x109f).contains(c), !(0x1a00...0x1aaf).contains(c), !(0xaa60...0xaa7f).contains(c) { kinds[c] |= sign }
        }
        for r in spaces { for c in r { kinds[c] = space } }
        return kinds
    }()

    /// Counts about `most` units more of a part of a text and says where it stopped (never inside a character).
    mutating func add(_ text: NSString, _ range: NSRange, from at: Int, most: Int, lineBreak: unichar = 10) -> Int {
        let last = NSMaxRange(range)
        guard at < last else { return last }
        return Self.kinds.withUnsafeBufferPointer { kinds in
            func kind(_ i: Int) -> UInt8 { kinds[Int(text.character(at: i))] }
            var to = most < last - at ? at + max(1, most) : last
            while to < last, (kind(to) | kind(to - 1)) & Self.joins != 0 || text.character(at: to - 1) == 13 { to += 1 }
            let low = max(range.location, at - 1), high = min(last, to + 1)                      // with a neighbour on each side
            let units = [unichar](unsafeUninitializedCapacity: high - low) { buffer, n in
                text.getCharacters(buffer.baseAddress!, range: NSRange(location: low, length: high - low))
                n = high - low
            }
            units.withUnsafeBufferPointer { units in
                let first = at - low, end = to - low
                var i = first
                while i < end {
                    let unit = units[i], kind = kinds[Int(unit)]
                    if kind & Self.space != 0 { inWord = false } else if kind & Self.word != 0, !inWord { inWord = true; words += 1 }
                    if unit == lineBreak { breaks += 1 }
                    if unit == 13 { cr += 1 }
                    if unit == 10 {
                        if i > 0, units[i - 1] == 13 { crlf += 1; cr -= 1; i += 1; continue }
                        lf += 1
                    }
                    if kind & Self.joins == 0 { characters += 1; i += 1; continue }
                    var stop = i, signs = Self.sign
                    while stop < end, kinds[Int(units[stop])] & Self.joins != 0 {
                        let k = kinds[Int(units[stop])]
                        signs &= k
                        if k & Self.word != 0, !inWord { inWord = true; words += 1 }
                        stop += 1
                    }
                    if signs == 0 || i == 0 || kinds[Int(units[i - 1])] & Self.word == 0 {       // else accents on a letter: the letter is counted
                        let a = max(i - 1, 0), b = min(stop + 1, units.count)                    // the neighbours are counted by themselves
                        characters += String(decoding: units[a..<b], as: UTF16.self).count - (i - a) - (b - stop)
                    }
                    i = stop
                }
            }
            return to
        }
    }

    /// Whether a place may lie inside a character: a count must not go on from there.
    static func mayCut(_ text: NSString, at: Int) -> Bool {
        guard at > 0, at < text.length else { return false }
        let a = text.character(at: at - 1), b = text.character(at: at)
        return a == 13 && b == 10 || (kinds[Int(a)] | kinds[Int(b)]) & joins != 0
    }

    /// All of a text, or of a part of it.
    static func of(_ text: NSString, _ range: NSRange? = nil, lineBreak: unichar = 10) -> Counts {
        let range = range ?? NSRange(location: 0, length: text.length)
        var c = Counts()
        _ = c.add(text, range, from: range.location, most: range.length, lineBreak: lineBreak)
        return c
    }
}
