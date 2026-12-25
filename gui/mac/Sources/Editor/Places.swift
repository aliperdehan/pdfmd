import Foundation

/// Places of a text as people write them. The page has the same rules in js/places.js; tests/fixtures/place-cases.json holds the cases both run.
enum Places {
    /// "120" is that line, "120:5" its fifth character, "-1" the last line. A text with fewer lines gives its last one, or its first. nil = no place.
    static func read(_ text: String, lines: Int) -> (line: Int, column: Int)? {
        let text = text.trimmingCharacters(in: .whitespacesAndNewlines)
        guard text.range(of: "^-?[0-9]{1,9}(:[0-9]{1,9})?$", options: .regularExpression) != nil else { return nil }
        let n = text.split(separator: ":").map { Int($0) ?? 1 }
        return (min(max(n[0] < 0 ? lines + 1 + n[0] : n[0], 1), lines), max(n.count > 1 ? n[1] : 1, 1))
    }
    /// Where the character of that number starts in a line, in UTF-16 units; past the line's end, the end. An emoji is one character.
    static func offset(ofColumn column: Int, in line: String) -> Int {
        (line.index(line.startIndex, offsetBy: column - 1, limitedBy: line.endIndex) ?? line.endIndex).utf16Offset(in: line)
    }
}
