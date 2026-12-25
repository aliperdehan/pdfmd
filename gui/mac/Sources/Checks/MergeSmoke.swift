import Foundation

/// `pdfmdedit --smoke-merge CASES`: a file that another program changed, against the cases the page runs too (tests/fixtures/merge-cases.json); the edits must make the text as well.
enum MergeSmoke {
    static func run(_ cases: String) {
        let list = (try? JSONSerialization.jsonObject(with: Data(contentsOf: URL(fileURLWithPath: cases)))) as? [[String: Any]] ?? []
        func marks(_ from: Any?) -> [Merge.Mark] {
            (from as? [[String: Any]] ?? []).map { Merge.Mark(kind: .init(rawValue: $0["kind"] as! String)!, from: $0["from"] as! Int, to: $0["to"] as! Int, old: $0["old"] as! [String], theirs: $0["theirs"] as? [String] ?? []) }
        }
        /// Compared by their UTF-16 units: `==` takes two ways of writing an accent for one.
        func units(_ marks: [Merge.Mark]) -> [[[UInt16]]] { marks.map { m in [Array("\(m.kind) \(m.from) \(m.to)".utf16)] + (m.old + ["|"] + m.theirs).map { Array($0.utf16) } } }
        var wrong: [String] = []
        for c in list {
            let why = c["why"] as! String, mine = c["mine"] as! String, after = c["after"] as! [String: Any]
            let r = Merge.merge(base: c["base"] as! String, mine: mine, disk: c["disk"] as! String, marks: marks(c["marks"]))
            let made = NSMutableString(string: mine)
            for e in r.edits.reversed() { made.replaceCharacters(in: e.range, with: e.put) }
            if !(r.text as NSString).isEqual(to: after["text"] as! String) { wrong.append("\(why): the text \(r.text.debugDescription)") }
            else if !made.isEqual(to: r.text) { wrong.append("\(why): the edits make \((made as String).debugDescription)") }
            else if units(r.marks) != units(marks(after["marks"])) { wrong.append("\(why): the marks \(r.marks)") }
            else if let share = after["share"] as? Int, share != r.share { wrong.append("\(why): \(r.share) per cent") }
        }
        print("\(!list.isEmpty && wrong.isEmpty ? "ok  " : "FAIL") the \(list.count) shared cases \(wrong.first ?? "")")
        exit(list.isEmpty || !wrong.isEmpty ? 1 : 0)
    }
}
