import Foundation

/// What is marked at the caret: the bracket beside it with its partner, and the other places of a selected word. The page has the same rules in
/// js/pairs.js; tests/fixtures/pair-cases.json holds the cases both run.
enum Pairs {
    private static let open = [40, 91, 123] as [unichar], close = [41, 93, 125] as [unichar]        // ( [ {  and  ) ] }
    private static let letters = CharacterSet.alphanumerics                                         // letters, digits and accents

    /// The places of both brackets. The one before the caret goes first, since it was typed last; each kind counts for itself; `limit` = how far to look (0 = to the end).
    static func bracket(in text: NSString, at caret: Int, limit: Int) -> (at: Int, other: Int)? {
        let length = text.length
        for at in [caret - 1, caret] where at >= 0 && at < length {
            let own = text.character(at: at), far = limit > 0 ? limit : length
            let forward = open.contains(own)
            guard let kind = (forward ? open : close).firstIndex(of: own) else { continue }
            let other = (forward ? close : open)[kind]
            var depth = 1, buffer = [unichar](repeating: 0, count: 4096)
            var from = forward ? at + 1 : at                                                        // the edge that is reached so far
            let last = forward ? min(length, at + 1 + far) : max(0, at - far)
            while from != last {
                let n = min(buffer.count, abs(last - from)), start = forward ? from : from - n
                text.getCharacters(&buffer, range: NSRange(location: start, length: n))
                for k in 0..<n {
                    let i = forward ? k : n - 1 - k
                    if buffer[i] == own { depth += 1 } else if buffer[i] == other { depth -= 1; if depth == 0 { return (at, start + i) } }
                }
                from = forward ? from + n : start
            }
        }
        return nil
    }

    /// Whether a letter stands right before (or at) a place, one of the rarer ones of two units too.
    private static func letter(_ text: NSString, before at: Int) -> Bool { at > 0 && scalar(text, text.rangeOfComposedUnit(at: at - 1)) }
    private static func letter(_ text: NSString, at: Int) -> Bool { at < text.length && scalar(text, text.rangeOfComposedUnit(at: at)) }
    private static func scalar(_ text: NSString, _ r: NSRange) -> Bool { text.substring(with: r).unicodeScalars.first.map(letters.contains) ?? false }
    private static func alone(_ text: NSString, _ r: NSRange) -> Bool { !letter(text, before: r.location) && !letter(text, at: NSMaxRange(r)) }

    /// What is selected, when it is a word or several in one line.
    static func word(in text: NSString, _ r: NSRange) -> String? {
        guard r.length > 0, text.rangeOfCharacter(from: CharacterSet(charactersIn: "\r\n"), options: .literal, range: r).location == NSNotFound,
              letter(text, at: r.location), letter(text, before: NSMaxRange(r)), alone(text, r) else { return nil }
        return text.substring(with: r)
    }

    /// Where else the word stands in a part of the text, as a whole word; `except` = where it is selected.
    static func same(as word: String, in text: NSString, within part: NSRange, except: Int) -> [NSRange] {
        var out: [NSRange] = [], from = part.location
        while from < NSMaxRange(part) {
            let r = text.range(of: word, options: .literal, range: NSRange(location: from, length: NSMaxRange(part) - from))
            guard r.location != NSNotFound else { break }
            let whole = alone(text, r)
            if whole, r.location != except { out.append(r) }
            from = whole ? NSMaxRange(r) : r.location + 1
        }
        return out
    }
}

private extension NSString {
    /// The unit at a place, with its other half when it is one of a surrogate pair.
    func rangeOfComposedUnit(at i: Int) -> NSRange {
        let c = character(at: i)
        if UTF16.isTrailSurrogate(c), i > 0, UTF16.isLeadSurrogate(character(at: i - 1)) { return NSRange(location: i - 1, length: 2) }
        if UTF16.isLeadSurrogate(c), i + 1 < length, UTF16.isTrailSurrogate(character(at: i + 1)) { return NSRange(location: i, length: 2) }
        return NSRange(location: i, length: 1)
    }
}
