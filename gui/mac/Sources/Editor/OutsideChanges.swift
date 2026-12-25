import Cocoa

/// What another program changed in the file while it is open, in the text of its window (`Merge` says what). Lines that were taken from the file have a sign at their edge; a click on it
/// opens the old lines in a card under them, with Put Back and Keep. Where the window has changes of its own in the same lines, those stay and the file's are in a card that is always
/// open, with Use This and Keep Mine. A sign goes when its lines are edited; what both changed goes only with a click.
///
/// The cards are views, not text: the paragraph over a card gets a margin below it (TextKit 2: its layout fragment's; TextKit 1: its last line's), so neither the text nor its undo
/// stack knows of them. Taking the file's changes, Put Back and Use This are ordinary edits, one undo step each, and undo brings the signs back as well.
final class OutsideChanges: NSObject, TextFollower {
    struct Place {
        let id: Int
        let kind: Merge.Mark.Kind
        /// Its lines, each with its line break. Empty when there are none (`gone`: something was taken out here), or when it is the empty line at the end.
        var range: NSRange
        var gone: Bool
        /// It goes to the end of the text (`gone`: it stands after the last line).
        var last: Bool
        let old: [String], theirs: [String]
        var open: Bool

        /// They have a line in common.
        func crosses(_ other: Place) -> Bool { range.location < NSMaxRange(other.range) && other.range.location < NSMaxRange(range) }
        /// The order of places that start at the same character.
        var rank: Int { !gone ? 1 : last ? 2 : 0 }
    }

    private(set) var places: [Place] = []
    private var cards: [Int: ChangeCard] = [:]
    private var signs: [Int: ChangeSign] = [:]
    private unowned let tv: EditorTextView
    private let visible: () -> NSRange?
    /// Called when a place came or went.
    var changed: (() -> Void)?
    /// Called when the window's lines were chosen over the file's: the text did not change, and yet it is one that the file does not have.
    var kept: (() -> Void)?
    private var nextID = 0

    var taken: Int { places.filter { $0.kind == .taken }.count }
    var both: Int { places.filter { $0.kind == .both }.count }

    /// A place that waits for a choice, told by its two versions: whether it was seen is a question of which one it is, not of how many there are.
    struct Waiting: Equatable { let old: [String], theirs: [String] }
    var waiting: [Waiting] { places.filter { $0.kind == .both }.map { Waiting(old: $0.old, theirs: $0.theirs) } }
    /// Whether one waits that is not among these: nobody knows of it yet.
    func unseen(_ seen: [Waiting]) -> Bool {
        var left = seen
        return waiting.contains { w in
            guard let i = left.firstIndex(of: w) else { return true }
            left.remove(at: i)
            return false
        }
    }
    /// Keep Mine: the places that are settled. It is no change of the text, so undo has no step for it, and must not bring such a place back with a step from before it.
    private var settled: Set<Int> = []

    init(_ tv: EditorTextView, visible: @escaping () -> NSRange?) {
        self.tv = tv
        self.visible = visible
        super.init()
        tv.follower = self
        let center = NotificationCenter.default
        if let storage = tv.textStorage { center.addObserver(self, selector: #selector(edited(_:)), name: NSTextStorage.didProcessEditingNotification, object: storage) }
        center.addObserver(self, selector: #selector(resized), name: NSView.frameDidChangeNotification, object: tv)
        if let clip = tv.enclosingScrollView?.contentView { center.addObserver(self, selector: #selector(scrolled), name: NSView.boundsDidChangeNotification, object: clip) }
    }

    deinit { NotificationCenter.default.removeObserver(self) }

    private var text: NSMutableString { tv.textStorage?.mutableString ?? "" }

    /// The text was loaded anew: nothing of it is marked.
    func reset() { settled = []; show([]) }

    private func show(_ new: [Place]) {
        guard !(new.isEmpty && places.isEmpty) else { return }
        places = new
        arrange()
        changed?()
    }

    // MARK: lines and characters

    /// The marks as `Merge` has them, in lines of the text as it is now.
    var marks: [Merge.Mark] {
        guard !places.isEmpty else { return [] }
        let starts = Merge.starts(text), count = starts.count, length = text.length
        func line(_ at: Int) -> Int {       // the line that holds this character
            var lo = 0, hi = count
            while hi - lo > 1 { let m = (lo + hi) / 2; if starts[m] <= at { lo = m } else { hi = m } }
            return lo
        }
        return places.map { p in
            let end = NSMaxRange(p.range), atEnd = p.last && end == length
            var from = line(p.range.location), to = line(end)
            if p.gone { from = atEnd ? count : from; to = from } else { to = max(from + 1, atEnd ? count : starts[to] == end ? to : to + 1) }
            return Merge.Mark(kind: p.kind, from: from, to: to, old: p.old, theirs: p.theirs)
        }
    }

    private func places(of marks: [Merge.Mark], before: [Place]) -> [Place] {
        let starts = marks.isEmpty ? [] : Merge.starts(text), length = text.length
        var waiting = places.filter { $0.kind == .both }        // where those are now that waited before the change
        return marks.map { m in
            let from = m.from < starts.count ? starts[m.from] : length, to = m.to < starts.count ? starts[m.to] : length
            // one of them is the same place after it, not a new one; of two alike the nearer one
            let alike = m.kind == .both ? waiting.indices.filter { waiting[$0].old == m.old && waiting[$0].theirs == m.theirs } : []
            let id: Int
            if let i = alike.min(by: { abs(waiting[$0].range.location - from) < abs(waiting[$1].range.location - from) }) { id = waiting.remove(at: i).id } else { nextID += 1; id = nextID }
            return Place(id: id, kind: m.kind, range: NSRange(location: from, length: max(0, to - from)), gone: m.from == m.to, last: m.to >= starts.count, old: m.old, theirs: m.theirs,
                         open: m.kind == .both || before.contains { $0.open && $0.kind == .taken && $0.old == m.old })
        }
    }

    // MARK: the changes of the file

    /// Makes the text what the merge says, as one undo step, with the caret, the selection and the place on the screen where they were.
    func take(_ r: Merge.Result) {
        let before = places, selection = tv.selectedRange(), top = topParagraph()
        guard !r.edits.isEmpty else { show(places(of: r.marks, before: before)); return }
        change(r.edits.map { ($0.range, $0.put) }) { self.places(of: r.marks, before: before) }
        let from = Self.moved(selection.location, by: r.edits), to = selection.length == 0 ? from : Self.moved(NSMaxRange(selection), by: r.edits)
        tv.setSelectedRange(NSRange(location: from, length: max(0, to - from)))
        arrange()
        guard let top, let clip = tv.enclosingScrollView?.contentView, clip.bounds.minY > 0 else { return }
        let at = Self.moved(top.location, by: r.edits)
        hold(at, top.offset)
        let y = clip.bounds.minY
        // TextKit 2 finds out only now how high the lines above it are; nothing has been drawn yet
        DispatchQueue.main.async { [weak self] in if clip.bounds.minY == y { self?.hold(at, top.offset) } }
    }

    /// Scrolls so that a paragraph is this far above the top of the view.
    private func hold(_ location: Int, _ offset: CGFloat) {
        guard let scroll = tv.enclosingScrollView, let now = band(at: location) else { return }
        let clip = scroll.contentView, y = max(0, now.top + offset)
        if abs(y - clip.bounds.minY) > 0.5 { clip.scroll(to: NSPoint(x: clip.bounds.minX, y: y)); scroll.reflectScrolledClipView(clip) }
    }

    /// Where a character is after the edits. One in a replaced stretch keeps its distance from the start of it; new lines before a line push it down, new lines after the end of the text do not.
    static func moved(_ at: Int, by edits: [Merge.Edit]) -> Int {
        var delta = 0
        for e in edits {
            let put = (e.put as NSString).length, from = e.range.location, to = NSMaxRange(e.range)
            if from > at { break }
            if from == at, e.range.length == 0 { if e.put.hasPrefix("\n") || e.put.hasPrefix("\r") { continue } }
            else if at < to { return from + delta + min(at - from, put) }
            delta += put - e.range.length
        }
        return at + delta
    }

    /// The same lines with other ends, as one undo step: the places stay on their lines, the caret and what is seen with them.
    func rewrite(_ new: String) {
        let old = text, whole = NSRange(location: 0, length: old.length), on = marks, before = places, selection = tv.selectedRange(), top = topParagraph()
        guard !old.isEqual(to: new) else { return }
        func line(_ at: Int, _ starts: [Int]) -> (Int, Int) { let i = (starts.firstIndex { $0 > at } ?? starts.count) - 1; return (i, at - starts[i]) }
        let was = Merge.starts(old), places = [selection.location, NSMaxRange(selection), top?.location ?? 0].map { line($0, was) }
        change([(whole, new)]) { self.places(of: on, before: before) }
        let now = Merge.starts(text), there = places.map { i, far in i + 1 < now.count ? min(now[i] + far, now[i + 1] - 1) : min(now[i] + far, text.length) }
        tv.setSelectedRange(NSRange(location: there[0], length: max(0, there[1] - there[0])))
        arrange()
        if let top { hold(there[2], top.offset) }
    }

    /// Edits of this window's own making (rising, in characters of the text as it is), one undo step; `after` gives the places the new text has.
    private func change(_ edits: [(NSRange, String)], _ after: () -> [Place]) {
        guard let storage = tv.textStorage else { return }
        let undo = tv.undoManager, before = places, own = undo?.groupingLevel == 0 && undo?.groupsByEvent == true
        tv.unmarkText()
        tv.breakUndoCoalescing()
        if own { undo?.groupsByEvent = false; undo?.beginUndoGrouping() }       // closed below: the document counts the change now, not at the end of the event
        let there = edits.map { ($0.0, ($0.1 as NSString).length) }
        var moved = 0
        let back = there.map { r, n -> (NSRange, Int) in defer { moved += n - r.length }; return (NSRange(location: r.location + moved, length: n), r.length) }
        remember(undo: .places(before), redo: .edits(there))
        if tv.shouldChangeText(inRanges: edits.map { NSValue(range: $0.0) }, replacementStrings: edits.map(\.1)) {
            storage.beginEditing()
            for (range, put) in edits.reversed() { storage.replaceCharacters(in: range, with: NSAttributedString(string: put, attributes: tv.typingAttributes)) }
            storage.endEditing()
            tv.didChangeText()
        }
        let now = after(), waiting = { (list: [Place]) in Set(list.filter { $0.kind == .both }.map(\.id)) }
        remember(undo: .edits(back), redo: .places(now, chosen: waiting(before).subtracting(waiting(now))))
        if own { undo?.endUndoGrouping(); undo?.groupsByEvent = true }
        show(now)
    }

    /// What undo and redo do beside the text's own step. One of these is registered before that step and one after it, so the first to run finds the text as it was and tells which edits
    /// come (AppKit makes them as one, from the first to the last, and a place between them would seem to be edited); the last finds it as it will be and sets the places.
    private enum Step {
        case edits([(NSRange, Int)])
        /// The places of that moment, and those whose choice is made by going there (redo of Use This).
        case places([Place], chosen: Set<Int> = [])
    }
    private func remember(undo: Step, redo: Step) {
        tv.undoManager?.registerUndo(withTarget: self) { me in
            switch undo {
            case .edits(let edits): me.exact = edits; me.done = false; me.lengthBefore = me.text.length
            case .places(let list, let chosen): me.go(to: list, chosen: chosen)
            }
            me.remember(undo: redo, redo: undo)
        }
    }

    /// The places of another moment, and with them every place that waits for a choice now. Undo takes back what is in the text; the file has the other program's lines still, and without
    /// their place the next save would write over lines that nobody has decided about.
    private func go(to list: [Place], chosen: Set<Int>) {
        exact = nil; done = false
        let waiting = places.filter { $0.kind == .both && !chosen.contains($0.id) }
        var kept = list.filter { !settled.contains($0.id) }
        var others = waiting.filter { w in !kept.contains { $0.id == w.id } }       // what the list has is where it was at that moment
        while true {        // two in one place: one that waits stays, where it is now
            let cut = Set(kept.filter { p in others.contains { $0.crosses(p) || p.kind == .both && $0.range.location == p.range.location } }.map(\.id))
            if cut.isEmpty { break }
            kept.removeAll { cut.contains($0.id) }
            others += waiting.filter { cut.contains($0.id) }
        }
        show((kept + others).sorted { ($0.range.location, $0.rank) < ($1.range.location, $1.rank) })
    }

    // MARK: what the user does with a place

    func toggle(_ id: Int) {
        guard let i = places.firstIndex(where: { $0.id == id && $0.kind == .taken }) else { return }
        places[i].open.toggle()
        arrange()
    }

    /// The lines stay as they are now: the place is no longer one.
    func keep(_ id: Int) { drop { $0.id == id } }
    func keepAll() { drop { $0.kind == .taken } }
    func keepMine() { drop { $0.kind == .both } }
    private func drop(_ which: (Place) -> Bool) {
        let waiting = both
        settled.formUnion(places.filter { $0.kind == .both && which($0) }.map(\.id))
        show(places.filter { !which($0) })
        if both < waiting { kept?() }
    }

    /// The other lines take the place's: what stood there before, or what the other program wrote.
    func putOther(_ id: Int) {
        guard let i = places.firstIndex(where: { $0.id == id }) else { return }
        let m = marks[i], e = Merge.edit(m.from, m.to, put: m.kind == .both ? m.theirs : m.old, in: text), rest = places.filter { $0.id != id }
        change([(e.range, e.put)]) { self.follow(rest, [(e.range, (e.put as NSString).length)]) }
        tv.setSelectedRange(NSRange(location: min(e.range.location, text.length), length: 0))
    }

    /// All lines the program changed are again what they were, in one step.
    func putAllBack() {
        let all = marks.filter { $0.kind == .taken }, rest = places.filter { $0.kind == .both }
        guard !all.isEmpty else { return }
        let whole = Merge.putBack(all, in: text as String)
        change(whole.map { ($0.range, $0.put) }) { self.follow(rest, whole.map { ($0.range, ($0.put as NSString).length) }) }
    }

    /// The place after the caret (the first when there is none).
    func next(after caret: Int, only kind: Merge.Mark.Kind? = nil) -> Place? {
        let all = places.filter { kind == nil || $0.kind == kind }
        return all.first { $0.range.location > caret } ?? all.first
    }
    func open(_ id: Int) { if let p = places.first(where: { $0.id == id }), !p.open { toggle(id) } }

    // MARK: places follow the typing

    private var coming: [(NSRange, Int)]?       // the edits that are about to be made; nil = not told
    private var exact: [(NSRange, Int)]?        // the same, as a step of undo or redo knows them: whole lines, and never those of a place that waits
    private var lengthBefore = 0                // of the text before that step
    private var done = false                    // they are in the places already

    func textWillChange(_ ranges: [NSRange], _ strings: [String]) {
        guard ranges.count == strings.count else { return }
        coming = zip(ranges, strings).map { ($0, ($1 as NSString).length) }.sorted { $0.0.location < $1.0.location }
        done = false
    }

    @objc private func edited(_ note: Notification) {
        guard let storage = note.object as? NSTextStorage, storage.editedMask.contains(.editedCharacters), !(places.isEmpty && room.isEmpty) else { return }
        if exact != nil || coming != nil, done { return }
        if exact == nil, coming == nil { DispatchQueue.main.async { [weak self] in self?.textChanged() } }      // undo of typing: AppKit tells of it neither before nor after
        let edits = exact ?? coming ?? [(NSRange(location: storage.editedRange.location, length: storage.editedRange.length - storage.changeInLength), storage.editedRange.length)]
        done = true
        places = follow(places, edits)
        room = Dictionary(room.compactMap { at, height in Self.shift(at, edits).map { ($0, height) } }) { a, _ in a }
    }

    func textChanged() {
        coming = nil; exact = nil; done = false
        guard !(places.isEmpty && room.isEmpty && cards.isEmpty && signs.isEmpty) else { return }
        arrange()
        changed?()
    }

    /// The start of a paragraph after the edits; nil when it was taken out.
    private static func shift(_ at: Int, _ edits: [(NSRange, Int)]) -> Int? {
        var delta = 0
        for (r, n) in edits {
            if r.location >= at { break }
            if NSMaxRange(r) > at { return nil }
            delta += n - r.length
        }
        return at + delta
    }

    /// The places after the edits (rising; the text has them already). Taken lines that were edited are no longer a place; what both changed keeps what is written into it.
    private func follow(_ list: [Place], _ edits: [(NSRange, Int)]) -> [Place] {
        let now = text, lineBreak = exact != nil && now.range(of: "\r\n").location != NSNotFound ? 2 : 1
        return list.compactMap { place -> Place? in
            var p: Place? = place
            for (r, n) in edits.reversed() { p = p.flatMap { exact != nil && $0.kind == .both ? Self.pass($0, r, n, lengthBefore, lineBreak) : Self.follow($0, r, n) } }
            guard let q = p, NSMaxRange(q.range) <= now.length else { return nil }
            // the line break before it is gone: its first line is another one now
            if q.kind == .taken, q.range.location > 0, !(q.gone && q.last), ![10, 13].contains(now.character(at: q.range.location - 1)) { return nil }
            return q
        }.sorted { $0.range.location < $1.range.location }      // one that grew can start before its neighbour now
    }

    /// The same for undo and redo of whole lines beside a place that waits: what comes at its edge is not in it. At the end of the text an edit starts with the line break before its lines.
    private static func pass(_ place: Place, _ r: NSRange, _ n: Int, _ length: Int, _ lineBreak: Int) -> Place {
        var p = place
        let a = p.range.location, b = NSMaxRange(p.range), from = r.location, to = NSMaxRange(r), delta = n - r.length, tail = to == length && from > 0
        if p.gone, p.last { p.range.location += delta; return p }
        if tail, !p.gone, !p.last, from >= a, from < b {        // the lines after it go, and its last line break with them
            if n == 0 { p.range.length = from - a; p.last = true }
            return p
        }
        if tail, from == b, p.last {                            // lines come after it
            if n > 0 { p.range.length += lineBreak; p.last = false }
            return p
        }
        if to <= a { p.range.location += delta; return p }
        return from >= b ? p : follow(p, r, n) ?? p
    }

    private static func follow(_ place: Place, _ r: NSRange, _ n: Int) -> Place? {
        var p = place
        let a = p.range.location, b = NSMaxRange(p.range), from = r.location, to = NSMaxRange(r), delta = n - r.length
        if p.gone, p.last { p.range.location += delta; return p }                                                                          // after the last line, wherever that is now
        if to < a || to == a && (from < a || p.gone) && !(p.gone && r.length == 0) { p.range.location += delta; return p }      // before it
        if from > b || from == b && !p.last && (a < b || p.gone) { return p }                                                               // after it
        if p.gone, from == a || to == a { return p }                                                                                       // beside a place without lines
        guard p.kind == .both else { return nil }
        let start = min(a, from), end = p.gone ? start : max(b, to) + delta
        p.range = NSRange(location: start, length: max(0, end - start))
        if p.range.length == 0, !p.last { p.gone = true }
        return p
    }

    // MARK: the room for the cards

    /// The start of a paragraph and the margin below it; -1 stands for the margin above the first one.
    private var room: [Int: CGFloat] = [:]
    private static let above = -1, gap: CGFloat = 5

    /// The paragraph a card stands under: that of the last line of its place, or the one before it when the place has no lines.
    private func anchor(_ p: Place) -> Int {
        if p.gone, p.range.location == 0 { return Self.above }
        let at = p.gone ? p.range.location - 1 : max(p.range.location, NSMaxRange(p.range) - 1)
        return text.paragraphRange(for: NSRange(location: min(max(0, at), text.length), length: 0)).location
    }

    /// What is seen of the text from side to side: the line numbers lie over the left end of the text view's visible part.
    private var sides: (left: CGFloat, right: CGFloat) {
        let seen = tv.visibleRect, scroll = tv.enclosingScrollView, numbers = scroll?.rulersVisible == true && scroll?.hasVerticalRuler == true ? scroll?.verticalRulerView?.frame.width ?? 0 : 0
        return (max(0, seen.minX + numbers), seen.maxX)
    }
    /// From the edge to the text.
    private var margin: CGFloat { tv.textContainerInset.width + (tv.textContainer?.lineFragmentPadding ?? 0) }
    private static let edge: CGFloat = 3
    private var cardWidth: CGFloat { max(120, sides.right - sides.left - Self.edge - margin) }

    /// Makes the cards and signs that the places need, gives the cards their room and puts everything in its place.
    private func arrange() {
        let wanted = Set(places.filter(\.open).map(\.id)), here = Set(places.map(\.id))
        let gone = Set(places.filter(\.gone).map(\.id))
        for (id, card) in cards where !wanted.contains(id) || card.gone != gone.contains(id) { card.removeFromSuperview(); cards[id] = nil }
        for (id, sign) in signs where !here.contains(id) { sign.removeFromSuperview(); signs[id] = nil }
        var new: [Int: CGFloat] = [:]
        for p in places where p.open {
            let card = cards[p.id] ?? make(p)
            cards[p.id] = card
            card.frame.size = NSSize(width: cardWidth, height: card.height(for: cardWidth))
            new[anchor(p), default: Self.gap] += card.frame.height + Self.gap
        }
        laidOut = cardWidth
        if new != room {
            let old = room
            room = new
            tv.look?.room = new.isEmpty ? nil : { [weak self] in self?.room(at: $0) ?? (0, 0) }
            let length = text.length
            for at in Set(old.keys).union(new.keys) where old[at] != new[at] && at <= length { tv.look?.layOutAgain(text.paragraphRange(for: NSRange(location: max(0, at), length: 0))) }
        }
        settle()
        if !places.isEmpty { DispatchQueue.main.async { [weak self] in self?.settle() } }        // TextKit 2 knows where a paragraph is only once it has laid out what is above it
    }
    private var laidOut: CGFloat = 0

    /// What the lines are told (`LineLook`): the cards that stand under the paragraph that starts at a character, and above the first one.
    private func room(at paragraph: Int) -> (above: CGFloat, below: CGFloat) { (paragraph == 0 ? room[Self.above] ?? 0 : 0, room[paragraph] ?? 0) }

    // MARK: where everything is

    @objc private func scrolled() { settle() }
    @objc private func resized() { if !places.isEmpty, abs(cardWidth - laidOut) > 0.5, !cards.isEmpty { arrange() } else { settle() } }

    /// A paragraph on the screen: the top of its first line, the bottom of its last one, and where it ends with its margin.
    private struct Band { let top: CGFloat, text: CGFloat, bottom: CGFloat }

    private func band(at location: Int) -> Band? {
        let y = tv.textContainerOrigin.y, length = text.length
        if let layout = tv.textLayoutManager, let content = layout.textContentManager {
            guard let at = content.location(content.documentRange.location, offsetBy: min(location, length)) else { return nil }
            var found: Band?
            layout.enumerateTextLayoutFragments(from: at, options: [.ensuresLayout]) { f in
                let r = f.layoutFragmentFrame, lines = f.textLineFragments.filter { $0.characterRange.length > 0 }
                found = Band(top: y + r.minY + (f.textLineFragments.first?.typographicBounds.minY ?? 0), text: y + r.minY + ((lines.last ?? f.textLineFragments.last)?.typographicBounds.maxY ?? r.height), bottom: y + r.maxY)
                return false
            }
            if found == nil, length > 0 {       // the empty line at the end is part of the last paragraph's frame
                layout.enumerateTextLayoutFragments(from: content.documentRange.endLocation, options: [.reverse, .ensuresLayout]) { f in
                    if let line = f.textLineFragments.last?.typographicBounds { found = Band(top: y + f.layoutFragmentFrame.minY + line.minY, text: y + f.layoutFragmentFrame.minY + line.maxY, bottom: y + f.layoutFragmentFrame.maxY) }
                    return false
                }
            }
            return found
        }
        guard let layout = tv.layoutManager else { return nil }
        let paragraph = text.paragraphRange(for: NSRange(location: min(location, length), length: 0))
        layout.ensureLayout(forCharacterRange: paragraph)
        guard paragraph.length > 0 else { let r = layout.extraLineFragmentRect; return Band(top: y + r.minY, text: y + r.maxY, bottom: y + r.maxY) }
        let glyphs = layout.glyphRange(forCharacterRange: paragraph, actualCharacterRange: nil)
        let first = layout.lineFragmentUsedRect(forGlyphAt: glyphs.location, effectiveRange: nil), last = NSMaxRange(glyphs) - 1
        return Band(top: y + first.minY, text: y + layout.lineFragmentUsedRect(forGlyphAt: last, effectiveRange: nil).maxY, bottom: y + layout.lineFragmentRect(forGlyphAt: last, effectiveRange: nil).maxY)
    }

    private func topParagraph() -> (location: Int, offset: CGFloat)? {
        guard let at = visible()?.location, let b = band(at: at) else { return nil }
        return (at, (tv.enclosingScrollView?.contentView.bounds.minY ?? 0) - b.top)
    }

    /// Puts the signs and cards of the lines on the screen where their lines are; the others are hidden.
    private func settle() {
        guard !places.isEmpty, let seen = visible() else { return }
        let from = seen.location, to = NSMaxRange(seen), length = text.length, (left, right) = sides
        var used: [Int: CGFloat] = [:]      // the room that cards above in the same margin take
        for p in places {
            let first = p.range.location, last = p.gone ? first : max(first, NSMaxRange(p.range) - 1)
            var place: NSRect?
            if first <= to, last >= from {
                if p.gone {
                    let y = first > 0 && first == length ? band(at: first - 1)?.text : band(at: first)?.top
                    place = y.map { NSRect(x: left, y: $0 - 5, width: right - left, height: 10) }
                } else if let top = band(at: max(first, from)), let end = band(at: min(last, to)) {
                    place = NSRect(x: left, y: top.top, width: right - left, height: max(2, end.text - top.top))
                }
            }
            if let place {
                let sign = signs[p.id] ?? sign(for: p)
                sign.gone = p.gone
                sign.frame = place
            } else { signs[p.id]?.removeFromSuperview(); signs[p.id] = nil }      // a file written anew can have thousands
            guard let card = cards[p.id] else { continue }
            let at = anchor(p)
            guard at <= to, at == Self.above ? from == 0 : at >= from, let b = band(at: max(0, at)), let h = room[at] else { card.isHidden = true; continue }
            let y = (at == Self.above ? b.top - h : b.bottom - h) + Self.gap + (used[at] ?? 0)
            used[at, default: 0] += card.frame.height + Self.gap
            card.isHidden = false
            card.frame.origin = NSPoint(x: left + Self.edge, y: y)
        }
    }

    private func sign(for p: Place) -> ChangeSign {
        let sign = ChangeSign()
        sign.tint = { p.kind == .both ? Palette.bothChanged : Palette.outside }
        sign.toolTip = p.kind == .both ? "You and another program changed these lines" : p.gone ? "Another program took lines out here: click to see them" : "Changed by another program: click to see what stood here"
        sign.setAccessibilityLabel(sign.toolTip)
        sign.pressed = { [weak self] in self?.toggle(p.id) }
        signs[p.id] = sign
        tv.addSubview(sign, positioned: .below, relativeTo: cards[p.id])
        return sign
    }

    private func make(_ p: Place) -> ChangeCard {
        let card: ChangeCard
        let run: (@escaping (OutsideChanges) -> Void) -> () -> Void = { act in { [weak self] in
            guard let self else { return }
            act(self)
            self.tv.window?.makeFirstResponder(self.tv)
        } }
        if p.kind == .both {
            card = ChangeCard(p.theirs.isEmpty ? "The other program took these lines out" : p.gone ? "The other program changed lines that you took out" : "The other program wrote",
                              lines: p.theirs, indent: margin - Self.edge, tint: { Palette.bothChanged }, actions: [
                ("Use This", "The other program's lines take the place of yours", run { $0.putOther(p.id) }), ("Keep Mine", "Your lines stay, the other program's go", run { $0.keep(p.id) })])
        } else {
            card = ChangeCard(p.old.isEmpty ? "These lines are new" : p.gone ? "These lines were taken out" : "Before", lines: p.old, indent: margin - Self.edge, tint: { Palette.outside }, actions: [
                (p.old.isEmpty ? "Take Out" : "Put Back", p.old.isEmpty ? "The new lines go again" : "The old lines take the place of the new ones", run { $0.putOther(p.id) }),
                ("Keep", "The lines stay as they are now and lose their mark", run { $0.keep(p.id) })])
        }
        card.gone = p.gone
        card.font = tv.font ?? editorFont()
        card.applyColours()
        tv.addSubview(card)
        return card
    }

    /// Another theme, font or setting.
    func lookChanged() {
        guard !places.isEmpty else { return }
        cards.values.forEach { $0.font = tv.font ?? editorFont(); $0.applyColours() }
        signs.values.forEach { $0.needsDisplay = true }
        arrange()
    }

    /// For the checks: the card of a place, and whether it is where its lines are.
    func card(_ id: Int) -> ChangeCard? { cards[id] }
    func sign(_ id: Int) -> ChangeSign? { signs[id] }
}
