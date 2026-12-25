// What another program changed in the file, in the text (js/merge.js says what): a bar beside lines that were taken from the file, with the old lines in a card under them at a click; and
// where the window has changes of its own in the same lines, the file's lines in a card that is always open. The cards are block widgets: the text and its undo history know nothing of
// them, only a change that puts lines in or takes them out remembers the places of before, so undo brings those back too. The Mac's window does the same (OutsideChanges.swift).
//
// A place: {id, kind: "taken"|"both", from, to, gone, last, old, theirs, open}. from..to are its lines, each with its line break; `gone`: it has none (something was taken out before
// the line at `from`); `last`: it goes to the end of the text (`gone`: it stands after the last line).
import {EditorView, Decoration, WidgetType, ViewPlugin, GutterMarker, gutter} from "@codemirror/view"
import {StateField, StateEffect, Transaction} from "@codemirror/state"
import {invertedEffects, isolateHistory} from "@codemirror/commands"

const setPlaces = StateEffect.define({map: (list, changes) => followAll(list, changes)})
const openPlace = StateEffect.define()
// Undo and redo: the places of that moment, and the ids of those whose choice is made by going there (redo of Use This).
const goTo = StateEffect.define({map: ({list, chosen}, changes) => ({list: followAll(list, changes), chosen})})
// Keep Mine: the ids of the places that are settled. It is no change of the text, so undo has no step for it, and must not bring such a place back with a step from before it.
const settle = StateEffect.define()
const settled = StateField.define({create: () => [], update: (ids, tr) => tr.effects.reduce((ids, e) => e.is(settle) ? ids.concat(e.value) : ids, ids)})

export const places = StateField.define({
  create: () => [],
  update(list, tr) {
    if (tr.docChanged && list.length) list = followAll(list, tr.changes, tr.state.doc, tr.effects.some(e => e.is(goTo)) && tr.startState.doc.length)
    for (const e of tr.effects) {
      if (e.is(setPlaces)) list = e.value
      else if (e.is(goTo)) { const ids = tr.startState.field(settled); list = goneTo(list, {...e.value, list: e.value.list.filter(p => !ids.includes(p.id))}) }
      else if (e.is(openPlace)) list = list.map(p => p.id === e.value.id ? {...p, open: e.value.open} : p)
    }
    return list
  },
})

// The places of another moment, and with them every place that waits for a choice now. Undo takes back what is in the text; the file has the other program's lines still, and without their
// place the next save would write over lines that nobody has decided about.
const crosses = (a, b) => a.from < b.to && b.from < a.to
function goneTo(now, {list, chosen}) {
  const waiting = now.filter(p => p.kind === "both" && !chosen.includes(p.id))
  let kept = list, others = waiting.filter(w => !list.some(p => p.id === w.id))       // what the list has is where it was at that moment
  for (;;) {      // two in one place: one that waits stays, where it is now
    const cut = kept.filter(p => others.some(w => crosses(w, p) || (p.kind === "both" && w.from === p.from)))
    if (!cut.length) return [...kept, ...others].sort(inOrder)
    kept = kept.filter(p => !cut.includes(p))
    others = others.concat(waiting.filter(w => cut.some(p => p.id === w.id)))
  }
}
const rank = p => !p.gone ? 1 : p.last ? 2 : 0, inOrder = (a, b) => a.from - b.from || rank(a) - rank(b)

// ---- places follow the typing: taken lines that are edited are no longer a place, what both changed keeps what is written into it
// `whole`: the length of the text before an undo or redo of whole lines, which never edits a place that waits: what comes at its edge is beside it.
function followAll(list, changes, doc, whole = false) {
  const edits = []
  changes.iterChanges((from, to, at, end) => edits.unshift({from, to, n: end - at}), true)
  const out = []
  for (const place of list) {
    let p = place
    for (const e of edits) if (p) p = whole !== false && p.kind === "both" ? pass(p, e, whole) : follow(p, e)
    // the line break before it is gone: its first line is another one now
    if (p && doc && p.kind === "taken" && p.from > 0 && !(p.gone && p.last) && doc.sliceString(p.from - 1, p.from) !== "\n") p = null
    if (p) out.push(p)
  }
  return out.sort((a, b) => a.from - b.from)      // one that grew can start before its neighbour now
}
function follow(p, {from, to, n}) {
  const a = p.from, b = p.to, delta = n - (to - from)
  if (p.gone && p.last) return {...p, from: a + delta, to: a + delta}
  if (to < a || (to === a && (from < a || p.gone) && !(p.gone && from === to))) return {...p, from: a + delta, to: b + delta}      // before it
  if (from > b || (from === b && (!p.last || p.gone) && (a < b || p.gone))) return p                                           // after it
  if (p.gone && (from === a || to === a)) return p                                                                              // beside a place without lines
  if (p.kind !== "both") return null
  const start = Math.min(a, from), end = p.gone ? start : Math.max(start, Math.max(b, to) + delta)
  return {...p, from: start, to: end, gone: p.gone || (start === end && !p.last)}
}

function pass(p, {from, to, n}, length) {
  const a = p.from, b = p.to, delta = n - (to - from), tail = to === length && from > 0       // at the end of the text an edit starts with the line break before its lines
  if (p.gone && p.last) return {...p, from: a + delta, to: a + delta}
  if (tail && from === b - 1 && !p.last) return n ? p : {...p, from: Math.min(a, from), to: from, last: true}                     // the lines after it go, and its last line break with them
  if (tail && from === b && p.last) return n ? {...p, to: b + 1, last: false} : p                                               // lines come after it
  if (to <= a) return {...p, from: a + delta, to: b + delta}
  return from >= b ? p : follow(p, {from, to, n})
}

// ---- lines and characters: merge.js counts lines
let nextId = 0
const lineOf = (doc, at) => doc.lineAt(at).number - 1
function marksOf(state) {
  const doc = state.doc
  return state.field(places).map(p => {
    let from = lineOf(doc, p.from), to
    if (p.gone) to = from = p.last ? doc.lines : from
    else to = Math.max(from + 1, p.last ? doc.lines : doc.lineAt(p.to).from === p.to ? lineOf(doc, p.to) : lineOf(doc, p.to) + 1)
    return {kind: p.kind, from, to, old: p.old, theirs: p.theirs}
  })
}
const same = (a, b) => a.length === b.length && a.every((l, i) => l === b[i])
function placesOf(marks, doc, before, waiting) {
  const at = line => line < doc.lines ? doc.line(line + 1).from : doc.length
  // a place that waited before the change (`waiting`: where those are now) is the same one after it, not a new one; of two alike the nearer one
  const idOf = m => {
    const from = at(m.from), alike = m.kind === "both" ? waiting.filter(p => same(p.old, m.old) && same(p.theirs, m.theirs)) : []
    if (!alike.length) return ++nextId
    const p = alike.reduce((a, b) => Math.abs(b.from - from) < Math.abs(a.from - from) ? b : a)
    waiting.splice(waiting.indexOf(p), 1)
    return p.id
  }
  return marks.map(m => ({
    id: idOf(m), kind: m.kind, from: at(m.from), to: at(m.to), gone: m.from === m.to, last: m.to >= doc.lines, old: m.old, theirs: m.theirs || [],
    open: m.kind === "both" || before.some(p => p.open && p.kind === "taken" && p.old.join("\n") === m.old.join("\n")),
  }))
}
// `put` in the place of lines from..to. Where the last line goes or something comes after it, the line break before it goes or comes with it.
function lineEdit(doc, from, to, put) {
  if (to < doc.lines) return {from: doc.line(from + 1).from, to: doc.line(to + 1).from, insert: put.map(l => l + "\n").join("")}
  if (!from) return {from: 0, to: doc.length, insert: put.join("\n")}
  return {from: from < doc.lines ? doc.line(from + 1).from - 1 : doc.length, to: doc.length, insert: put.map(l => "\n" + l).join("")}
}

// ---- what is seen
class Card extends WidgetType {
  constructor(p) { super(); this.p = p }
  eq(other) { return other.p.id === this.p.id && other.p.gone === this.p.gone }
  get estimatedHeight() { return 44 + 20 * Math.min(12, (this.p.kind === "both" ? this.p.theirs : this.p.old).length) }
  ignoreEvent() { return true }
  toDOM(view) {
    const {id, kind, gone, old, theirs} = this.p, both = kind === "both", lines = both ? theirs : old
    const card = document.createElement("div"), head = card.appendChild(document.createElement("div")), says = head.appendChild(document.createElement("span"))
    card.className = "cm-card " + kind; card.contentEditable = "false"
    says.textContent = both ? (!lines.length ? "The other program took these lines out" : gone ? "The other program changed lines that you took out" : "The other program wrote")
      : !lines.length ? "These lines are new" : gone ? "These lines were taken out" : "Before"
    const button = (text, title, run) => {
      const b = head.appendChild(document.createElement("button"))
      b.type = "button"; b.className = "btn"; b.textContent = text; b.title = title
      b.addEventListener("click", () => { run(); view.focus() })
    }
    if (both) {
      button("Use This", "The other program's lines take the place of yours", () => putOther(view, id))
      button("Keep Mine", "Your lines stay, the other program's go", () => keep(view, p => p.id === id))
    } else {
      button(lines.length ? "Put Back" : "Take Out", lines.length ? "The old lines take the place of the new ones" : "The new lines go again", () => putOther(view, id))
      button("Keep", "The lines stay as they are now and lose their mark", () => keep(view, p => p.id === id))
    }
    if (lines.length) card.appendChild(document.createElement("pre")).textContent = lines.join("\n")
    return card
  }
}
const cards = EditorView.decorations.compute([places], state => {
  const doc = state.doc
  return Decoration.set(state.field(places).filter(p => p.open).map(p =>
    Decoration.widget({widget: new Card(p), block: true, side: p.gone && !p.last ? -1 : 1})
      .range(p.gone ? p.from : doc.lineAt(p.last ? p.to : Math.max(p.from, p.to - 1)).to)), true)
})

class Bar extends GutterMarker {
  constructor(cls, title) { super(); this.cls = cls; this.title = title }
  eq(other) { return other.cls === this.cls }
  toDOM() { const b = document.createElement("div"); b.className = "cm-bar " + this.cls; b.title = this.title; return b }
}
const BARS = {
  taken: new Bar("taken", "Changed by another program: click to see what stood here"),
  gone: new Bar("taken gone", "Another program took lines out here: click to see them"),
  goneLast: new Bar("taken gone last", "Another program took lines out here: click to see them"),
  both: new Bar("both", "You and another program changed these lines"),
}
// the place a line belongs to, or stands beside
const placeAt = (list, line, doc) => list.find(p => p.gone ? (p.last ? line.to === doc.length : line.from === p.from) : line.from >= p.from && (line.from < p.to || (p.last && line.from <= p.to)))
const nameOf = p => p.kind === "both" ? "both" : p.gone ? (p.last ? "goneLast" : "gone") : "taken"

// only for the lines that are drawn: a file that was written anew can have thousands of places
const lines = ViewPlugin.fromClass(class {
  constructor(view) { this.read(view) }
  update(u) { if (u.docChanged || u.viewportChanged || u.startState.field(places) !== u.state.field(places)) this.read(u.view) }
  read(view) {
    const {from, to} = view.viewport, doc = view.state.doc, list = view.state.field(places)
    this.seen = list.length ? list.filter(p => p.to >= from && p.from <= to) : []
    const marks = []
    if (this.seen.length) for (let at = from; at <= to;) {
      const line = doc.lineAt(at), p = placeAt(this.seen, line, doc)
      if (p) marks.push(Decoration.line({class: "cm-outside " + BARS[nameOf(p)].cls}).range(line.from))
      at = line.to + 1
    }
    this.decorations = Decoration.set(marks)
  }
}, {decorations: v => v.decorations})
const at = (view, block) => { const seen = view.plugin(lines)?.seen; return seen?.length ? placeAt(seen, view.state.doc.lineAt(block.from), view.state.doc) : null }
const bars = gutter({
  class: "cm-bars",
  lineMarker(view, block) { const p = at(view, block); return p ? BARS[nameOf(p)] : null },
  lineMarkerChange: u => u.docChanged || u.viewportChanged || u.startState.field(places) !== u.state.field(places),
  domEventHandlers: {mousedown(view, block) { const p = at(view, block); if (p && p.kind === "taken") toggle(view, p.id); return !!p }},
})

export const outside = [
  settled, places, cards, lines, bars,
  // a change that sets places (the file's changes, Put Back, Use This) is undone with them; what an undo brings back to choose from, its redo chooses again
  invertedEffects.of(tr => {
    if (!tr.docChanged || !tr.effects.some(e => e.is(setPlaces) || e.is(goTo))) return []
    const list = tr.startState.field(places), waiting = l => l.filter(p => p.kind === "both").map(p => p.id), before = waiting(list)
    return [goTo.of({list, chosen: tr.isUserEvent("undo") ? waiting(tr.state.field(places)).filter(id => !before.includes(id)) : []})]
  }),
]

// ---- what is done with a place
function toggle(view, id, open) {
  const p = view.state.field(places).find(p => p.id === id)
  if (p) view.dispatch({effects: openPlace.of({id, open: open ?? !p.open})})
}
export const keeping = (state, which) => {
  const list = state.field(places)
  return {effects: [setPlaces.of(list.filter(p => !which(p))), settle.of(list.filter(p => p.kind === "both" && which(p)).map(p => p.id))]}
}
export function keep(view, which) { view.dispatch(keeping(view.state, which)) }
function change(view, edits, rest, extra) {
  const changes = view.state.changes(edits), doc = changes.apply(view.state.doc)
  view.dispatch({changes, effects: setPlaces.of(followAll(rest, changes, doc)), annotations: isolateHistory.of("full"), userEvent: "input.outside", ...extra})
}
function putOther(view, id) {
  const list = view.state.field(places), i = list.findIndex(p => p.id === id); if (i < 0) return
  const m = marksOf(view.state)[i], edit = lineEdit(view.state.doc, m.from, m.to, m.kind === "both" ? m.theirs : m.old)
  change(view, edit, list.filter(p => p.id !== id), {selection: {anchor: Math.min(edit.from + (edit.insert.startsWith("\n") ? 1 : 0), view.state.doc.length + edit.insert.length - (edit.to - edit.from))}})
}
export function putAllBack(view) {
  const doc = view.state.doc, all = marksOf(view.state).filter(m => m.kind === "taken"), edits = []
  for (const m of all) {                              // two that touch are one edit: at the end of the text they would both take the same line break
    const e = edits[edits.length - 1]
    if (e && e.to === m.from) { e.to = m.to; e.put = e.put.concat(m.old) } else edits.push({from: m.from, to: m.to, put: m.old})
  }
  if (edits.length) change(view, edits.map(e => lineEdit(doc, e.from, e.to, e.put)), view.state.field(places).filter(p => p.kind === "both"))
}
// The next place after the caret (the first one after the last), in the middle of the view, with what stood there before.
export function next(view, kind) {
  const list = view.state.field(places).filter(p => !kind || p.kind === kind), p = list.find(p => p.from > view.state.selection.main.head) || list[0]
  if (!p) return false
  view.dispatch({selection: {anchor: p.from}, effects: [openPlace.of({id: p.id, open: true}), EditorView.scrollIntoView(p.from, {y: "center"})]})
  view.focus()
  return true
}
export const marks = marksOf
// The spec of the change that a merge makes: the text's edits as one undo step, and the places of the new text. The caret and what is seen stay with their lines.
export function taking(state, edits, marks) {
  const changes = state.changes(edits.map(e => ({from: e.from, to: e.to, insert: e.put}))), doc = changes.apply(state.doc), before = state.field(places)
  return {changes, effects: setPlaces.of(placesOf(marks, doc, before, followAll(before.filter(p => p.kind === "both"), changes, doc))), annotations: [isolateHistory.of("full"), Transaction.addToHistory.of(edits.length > 0)], userEvent: "input.outside"}
}
