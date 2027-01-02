// The CodeMirror 6 implementation of the editor contract (see ../../js/editor.js). Built by ./build.sh into codemirror.js.
import {EditorView, keymap, lineNumbers, highlightActiveLine, drawSelection, Decoration, ViewPlugin} from "@codemirror/view"
import {EditorState, StateField, StateEffect, Compartment, Prec} from "@codemirror/state"
import {defaultKeymap, history, historyKeymap, undo, redo, isolateHistory} from "@codemirror/commands"
import {markdown} from "@codemirror/lang-markdown"
import {foldGutter, foldKeymap, indentUnit} from "@codemirror/language"
import Engine from "../../syntax/engine.js"
import {outside, places, marks as outsideMarks, taking, next, keep, keeping, putAllBack} from "./outside.js"
import {pressLine} from "./lines.js"
import {inline, setInline, setFound, step, softMarks} from "./inline.js"

// colours come from the page's CSS variables, so one theme (light and dark) serves the whole window
const look = EditorView.theme({
  "&": {height: "100%", color: "var(--ed-fg)", backgroundColor: "var(--ed-bg)"},
  ".cm-scroller": {fontFamily: "var(--mono)", fontSize: "var(--ed-size)", lineHeight: "1.55"},
  ".cm-content": {caretColor: "var(--ed-fg)", padding: "10px 0"},
  ".cm-line": {padding: "0 var(--ed-inset, 6px)"},
  ".cm-gutters": {backgroundColor: "var(--ed-bg)", color: "var(--ed-numbers, var(--ed-dim))", border: "none", borderRight: "var(--ed-numbers-edge, none)"},
  ".cm-activeLine": {backgroundColor: "var(--ed-line)"},
  ".cm-activeLineGutter": {backgroundColor: "var(--ed-line)", color: "var(--ed-fg)"},
  "&.cm-focused": {outline: "none"},
  ".cm-selectionBackground, &.cm-focused .cm-selectionBackground": {backgroundColor: "var(--ed-sel) !important"},
  ".cm-cursor": {borderLeftColor: "var(--ed-fg)"},
  ".cm-pair": {backgroundColor: "color-mix(in srgb, var(--ed-fg) var(--ed-pair, 18%), transparent)", borderRadius: "2px"},
  ".cm-found": {backgroundColor: "var(--ed-mirror)", borderRadius: "2px"},
  ".cm-found-now": {boxShadow: "0 0 0 1.5px var(--accent)"},
  ".cm-mirror": {backgroundColor: "var(--ed-mirror)", borderRadius: "2px"},
})
// The colours of the text come from the syntax table (../../syntax/syntaxes.json, read by syntax/engine.js): a mark with the class `syn-ROLE` on every
// run the table's rules colour, in the part of the text that is shown. The page's CSS gives each role its colour (the Mac app reads the same table).
const setSyntax = StateEffect.define()
const syntaxState = StateField.define({
  create: () => ({compiled: null, name: "markdown"}),
  update(value, tr) { for (const e of tr.effects) if (e.is(setSyntax)) return e.value; return value },
})
// What the whole text decides: where a front matter ends and which lines open or close a fence (parity). An edit reads the lines from its first change to its last again;
// the fences above stay, those below move along. All lines are read when the syntax or the front matter changes.
function regionsOf(state, tr, before) {
  const {compiled, name} = state.field(syntaxState), doc = state.doc
  if (!compiled) return {front: 0, fences: []}
  const syntax = compiled.syntaxes[name], fm = syntax.frontMatter
  const front = fm ? Engine.frontMatterEnd(compiled, name, doc.sliceString(0, fm.open.length + fm.scan)) : 0
  if (!syntax.fence) return {front, fences: []}
  let first = 1, last = doc.lines, above = [], below = []
  if (before && before.front === front) {
    let from = Infinity, to = 0
    tr.changes.iterChangedRanges((a, b) => { from = Math.min(from, a); to = Math.max(to, b) })
    const old = tr.startState.doc, start = old.lineAt(from).from, end = old.lineAt(to).to, by = doc.length - old.length
    first = doc.lineAt(start).number; last = doc.lineAt(end + by).number
    above = before.fences.filter(at => at < start); below = before.fences.filter(at => at > end).map(at => at + by)
  }
  const fences = above
  let at = doc.line(first).from
  for (const line of doc.iterLines(first, last + 1)) { if (at >= front && Engine.isFenceLine(compiled, name, line)) fences.push(at); at += line.length + 1 }
  for (const f of below) fences.push(f)
  return {front, fences}
}
const regions = StateField.define({
  create: state => regionsOf(state),
  update(value, tr) { return tr.effects.some(e => e.is(setSyntax)) ? regionsOf(tr.state) : tr.docChanged ? regionsOf(tr.state, tr, value) : value },
})
function colourMarks(view) {
  const state = view.state, {compiled, name} = state.field(syntaxState)
  if (!compiled) return Decoration.none
  const syntax = compiled.syntaxes[name], {front, fences} = state.field(regions), doc = state.doc, marks = []
  const add = (from, to, role) => marks.push(Decoration.mark({class: "syn-" + role}).range(from, to))
  const body = (syntaxName, from, to) => { if (to > from) for (const [a, b, role] of Engine.paint(compiled, syntaxName, doc.sliceString(from, to))) add(from + a, from + b, role) }
  let lastTo = -1
  for (const range of view.visibleRanges) {
    const lo = Math.max(doc.lineAt(range.from).from, lastTo), hi = doc.lineAt(range.to).to
    if (hi <= lo) continue
    lastTo = hi
    let cursor = lo
    if (lo < front) { body(syntax.frontMatter.syntax, lo, Math.min(hi, front)); cursor = Math.min(hi, front) }
    let i = 0
    while (i < fences.length && fences[i] < cursor) i++              // the fences before the part shown decide whether it starts inside code
    let inCode = i % 2 === 1, opener = inCode ? fences[i - 1] : -1
    // a fenced block: the rules of its language (the word on its opening line), else one role
    const code = (from, to) => {
      const lang = to > from && opener >= 0 ? Engine.languageOf(compiled, name, doc.lineAt(opener).text) : null
      if (lang) body(lang, from, to); else if (to > from) add(from, to, syntax.fences.role)
    }
    for (; i < fences.length && fences[i] < hi; i++) {
      if (inCode) code(cursor, fences[i]); else body(name, cursor, fences[i])
      const end = Math.min(doc.length, doc.lineAt(fences[i]).to + 1)
      add(fences[i], end, syntax.fences.role)
      if (!inCode) opener = fences[i]
      inCode = !inCode; cursor = end
    }
    if (cursor < hi) { if (inCode) code(cursor, hi); else body(name, cursor, hi) }
  }
  return Decoration.set(marks, true)
}
const colours = ViewPlugin.fromClass(class {
  constructor(view) { this.decorations = colourMarks(view) }
  update(u) { if (u.docChanged || u.viewportChanged || u.transactions.some(tr => tr.effects.some(e => e.is(setSyntax)))) this.decorations = colourMarks(u.view) }
}, {decorations: v => v.decorations})

// A line that is wrapped goes on as far in as it starts, by at most a share of the width (setIndent's `wrap`, in per cent; 0 = at the left edge). Only what is shown is looked at.
const setHang = StateEffect.define()
const hangLimit = StateField.define({create: () => 50, update(value, tr) { for (const e of tr.effects) if (e.is(setHang)) value = e.value; return value }})
function hangMarks(view) {
  const limit = view.state.field(hangLimit), tab = view.state.tabSize, out = []
  if (limit > 0) for (const {from, to} of view.visibleRanges) for (let at = from; at <= to;) {
    const line = view.state.doc.lineAt(at), white = /^[ \t]+/.exec(line.text)
    if (white) {
      let n = 0
      for (const c of white[0]) n = c === "\t" ? n - n % tab + tab : n + 1
      if (white[0].includes("\t")) n -= n % tab                  // the browser counts tab stops from where the other rows start
      if (n) out.push(Decoration.line({attributes: {style: `--in:min(${n}ch,${limit}%);padding-left:calc(var(--ed-inset, 6px) + var(--in));text-indent:calc(-1*var(--in))`}}).range(line.from))
    }
    at = line.to + 1
  }
  return Decoration.set(out, true)
}
const hang = ViewPlugin.fromClass(class {
  constructor(view) { this.decorations = hangMarks(view) }
  update(u) { if (u.docChanged || u.viewportChanged || u.startState.tabSize !== u.state.tabSize || u.startState.field(hangLimit) !== u.state.field(hangLimit)) this.decorations = hangMarks(u.view) }
}, {decorations: v => v.decorations})

// The bracket beside the caret with its partner, or the other places of the selected word on the screen (../../js/pairs.js, window.AppPairs).
const setPairs = StateEffect.define()
const pairRules = StateField.define({create: () => ({}), update(value, tr) { for (const e of tr.effects) if (e.is(setPairs)) value = e.value; return value }})
const pair = Decoration.mark({class: "cm-pair"})
function pairMarks(view) {
  const {doc, selection: {main, ranges}} = view.state, rules = view.state.field(pairRules), P = window.AppPairs, slice = (from, to) => doc.sliceString(from, to)
  let found = []
  if (!P || ranges.length > 1) return Decoration.none
  if (main.empty) { if (rules.brackets) found = (P.bracket(slice, doc.length, main.head, rules.limit) || []).map(at => pair.range(at, at + 1)) }
  else if (rules.words && main.to <= doc.lineAt(main.from).to) {
    const word = P.word(slice, doc.length, main.from, main.to)
    if (word) found = view.visibleRanges.flatMap(r => P.same(word, slice, doc.length, r.from, r.to, main.from)).map(at => pair.range(at, at + word.length))
  }
  return Decoration.set(found, true)
}
const pairs = ViewPlugin.fromClass(class {
  constructor(view) { this.decorations = pairMarks(view) }
  update(u) { if (u.docChanged || u.selectionSet || u.viewportChanged || u.startState.field(pairRules) !== u.state.field(pairRules)) this.decorations = pairMarks(u.view) }
}, {decorations: v => v.decorations})

// The matches of the find bar (../../js/findbar.js): start and end of each, in the order of the text. Only those on the screen are drawn; an edit moves them
// until the bar has looked again.
const found = Decoration.mark({class: "cm-found"}), foundNow = Decoration.mark({class: "cm-found cm-found-now"})
const finds = ViewPlugin.fromClass(class {
  constructor() { this.places = []; this.decorations = Decoration.none }
  update(u) {
    let fresh = u.viewportChanged || u.selectionSet
    for (const tr of u.transactions) for (const e of tr.effects) if (e.is(setFound)) { this.places = e.value; this.moved = null; fresh = true }
    if (u.docChanged) this.moved = this.moved ? this.moved.compose(u.changes) : u.changes
    if (!this.places.length) { this.decorations = Decoration.none; return }
    if (this.moved) { if (u.docChanged) this.decorations = this.decorations.map(u.changes); return }
    if (fresh) this.decorations = this.draw(u.view)
  }
  draw(view) {
    const p = this.places, s = view.state.selection.main, out = []
    let done = 0
    for (const {from, to} of view.visibleRanges) {
      let a = done, b = p.length / 2
      while (a < b) { const m = (a + b) >> 1; if (p[2 * m + 1] < from) a = m + 1; else b = m }
      for (; a < p.length / 2 && p[2 * a] <= to; a++) if (p[2 * a + 1] > p[2 * a]) out.push((p[2 * a] === s.from && p[2 * a + 1] === s.to ? foundNow : found).range(p[2 * a], p[2 * a + 1]))
      done = a
    }
    return Decoration.set(out)
  }
}, {decorations: v => v.decorations})

// decorate(ranges, cls): marks ranges with a class (the source side of "this part of the source is that part of the preview")
const setMarks = StateEffect.define()
const marks = StateField.define({
  create: () => Decoration.none,
  update(value, tr) {
    value = value.map(tr.changes)
    for (const e of tr.effects) if (e.is(setMarks)) {
      const doc = tr.state.doc.length
      value = Decoration.set(e.value.ranges.filter(r => r.from < r.to && r.to <= doc).map(r => Decoration.mark({class: e.value.cls}).range(r.from, r.to)), true)
    }
    return value
  },
  provide: f => EditorView.decorations.from(f),
})

window.AppSyntax = Engine
window.AppEditorCM = function (parent, initial, experimental = false) {
  let changeFn = () => {}, selectionFn = () => {}, outsideFn = () => {}, silent = false
  const states = new Map()
  let documentKey = null
  // Tab, Shift+Tab and Backspace as ../../js/insert.js has them (window.AppInsert), for the Mac's editor too; Esc and then Tab leaves the editor. Return is CodeMirror's.
  let indent = {width: 4, spaces: true}, wrap = 50, marked = {}
  let locked = false
  const lock = new Compartment(), lockLook = () => EditorState.readOnly.of(locked)
  const tabs = new Compartment(), tabLook = () => [EditorState.tabSize.of(indent.width), indentUnit.of(indent.spaces ? " ".repeat(indent.width) : "\t")]
  const press = name => v => {
    const s = v.state.selection.main, e = window.AppInsert && !v.state.readOnly ? window.AppInsert.key(name, v.state.doc.toString(), s.from, s.to, indent) : null
    if (!e) return false
    if (v.state.sliceDoc(e.from, e.to) !== e.put) v.dispatch({changes: {from: e.from, to: e.to, insert: e.put}, selection: {anchor: e.selFrom, head: e.selTo}, scrollIntoView: true, userEvent: name === "Backspace" ? "delete.backward" : "input"})
    return true
  }
  const tabKeys = Prec.high(keymap.of([{key: "Tab", run: press("Tab"), shift: press("Shift+Tab")}, {key: "Backspace", run: press("Backspace")}]))
  function newState(text) {
    return EditorState.create({
      doc: text || "",
      extensions: [
        lineNumbers({domEventHandlers: {mousedown: pressLine}}), foldGutter(), history(), drawSelection(), highlightActiveLine(), EditorView.lineWrapping,
        tabs.of(tabLook()), lock.of(lockLook()), tabKeys, hangLimit, hang, pairRules, pairs, markdown(), syntaxState, regions, colours, look, marks, finds, outside,
        experimental ? [inline, softMarks, Prec.high(keymap.of([{key: "ArrowDown", run: step(1)}, {key: "ArrowUp", run: step(-1)}]))] : [],
        keymap.of([...defaultKeymap, ...historyKeymap, ...foldKeymap]),
        EditorView.updateListener.of(u => {
          if (u.docChanged && !silent) changeFn()
          if (u.selectionSet || u.docChanged) selectionFn(selection())
          if (u.startState.field(places) !== u.state.field(places)) outsideFn()
        }),
      ],
    })
  }
  // The state of another tab; one that was never shown here, or has another text, gets a new one.
  function stateOf(key, text) {
    const s = states.get(key)
    return s && (text == null || s.doc.toString() === text) ? s : newState(text)
  }
  const view = new EditorView({parent, state: newState(initial)})
  const showKey = {}
  function selection() {
    const s = view.state.selection.main, line = view.state.doc.lineAt(s.head)
    return {from: s.from, to: s.to, line: line.number, start: line.from, at: s.head}
  }
  const chosen = () => view.state.selection.ranges.filter(r => !r.empty)
  return {
    kind: "codemirror",
    setText(text, key) {
      silent = true
      if (arguments.length > 1) {
        if (experimental) view.dispatch({effects: setInline.of([])})
        if (documentKey !== null) states.set(documentKey, view.state)
        documentKey = key
        const cached = states.get(key)
        view.setState(cached && cached.doc.toString() === text ? cached : newState(text))
        view.dispatch({effects: [tabs.reconfigure(tabLook()), lock.reconfigure(lockLook()), setHang.of(wrap), setPairs.of(marked)]})           // the setting may have changed while another tab was shown
      } else {
        view.dispatch({changes: {from: 0, to: view.state.doc.length, insert: text}})
      }
      silent = false
    },
    forgetDocument(key) {
      states.delete(key)
      if (documentKey === key) documentKey = null
    },
    getText: () => view.state.doc.toString(),
    size: () => view.state.doc.length,
    setIndent(width, spaces, wrapped = wrap) { indent = {width, spaces}; wrap = wrapped; view.dispatch({effects: [tabs.reconfigure(tabLook()), setHang.of(wrap)]}) },
    setReadOnly(on) { locked = on; view.dispatch({effects: lock.reconfigure(lockLook())}) },
    setPairs(rules) { marked = rules; view.dispatch({effects: setPairs.of(rules)}) },
    sizeChanged() { view.requestMeasure() },
    slice(from, to) { return view.state.sliceDoc(from, to) },
    selectedSize() { return chosen().reduce((n, r) => n + r.to - r.from, 0) },
    selectedTexts() { return chosen().map(r => view.state.sliceDoc(r.from, r.to)) },
    onChange(fn) { changeFn = fn },
    onSelection(fn) { selectionFn = fn },
    selection,
    setSelection(from, to) { view.dispatch({selection: {anchor: from, head: to == null ? from : to}, scrollIntoView: true}) },
    showFound(places) { view.dispatch({effects: setFound.of(places)}) },
    change(changes) { if (!locked) view.dispatch({changes, userEvent: "input.replace", annotations: isolateHistory.of("full"), scrollIntoView: true}) },
    scrollTo(line, column = 1) {
      const l = view.state.doc.line(Math.max(1, Math.min(line, view.state.doc.lines))), at = l.from + (column > 1 ? window.AppPlaces.offset(column, l.text) : 0)
      view.dispatch({selection: {anchor: at}, effects: EditorView.scrollIntoView(at, {y: "start", yMargin: 20})})
    },
    topPlace() {
      const box = view.scrollDOM
      if (box.scrollHeight <= box.clientHeight + 1) return null
      if (box.scrollTop <= 0) return 1
      if (box.scrollTop + box.clientHeight >= box.scrollHeight - 1) return Infinity
      const y = Math.max(0, box.getBoundingClientRect().top - view.documentTop), b = view.lineBlockAtHeight(y)
      return view.state.doc.lineAt(b.from).number + Math.min(0.999, Math.max(0, (y - b.top) / b.height))
    },
    // Lines that were never on the screen have a guessed height: what is right is known after they were drawn, so it is set a second time then.
    showPlace(place) {
      const box = view.scrollDOM
      const go = () => {
        if (place === Infinity) { box.scrollTop = box.scrollHeight; return }
        if (place <= 1) { box.scrollTop = 0; return }
        const n = Math.min(Math.floor(place), view.state.doc.lines), b = view.lineBlockAt(view.state.doc.line(n).from)
        box.scrollTop += view.documentTop - box.getBoundingClientRect().top + b.top + Math.min(1, place - n) * b.height
      }
      go()
      view.requestMeasure({key: showKey, read() {}, write: go})
    },
    onScroll(fn) { view.scrollDOM.addEventListener("scroll", fn, {passive: true}) },
    setSyntax(table, name) { view.dispatch({effects: setSyntax.of({compiled: table ? Engine.compile(table) : null, name: name || "markdown"})}) },
    decorate(ranges, cls) { view.dispatch({effects: setMarks.of({ranges, cls: cls || "cm-mirror"})}) },
    replaceSelection(text, selectInserted) {
      if (locked) return
      const s = view.state.selection.main
      view.dispatch({changes: {from: s.from, to: s.to, insert: text}, selection: selectInserted ? {anchor: s.from, head: s.from + text.length} : {anchor: s.from + text.length}, scrollIntoView: true})
      view.focus()
    },
    replaceRange(from, to, text, selFrom, selTo) {
      if (locked) return
      const a = selFrom == null ? from + text.length : selFrom
      view.dispatch({changes: {from, to, insert: text}, selection: {anchor: a, head: selTo == null ? a : selTo}, scrollIntoView: true})
      view.focus()
    },
    undo: () => undo(view), redo: () => redo(view),
    outside: {
      // the document that is shown, or the state of another tab; `text` is what the edits are made in
      take(key, edits, marks, text) {
        if (key === documentKey) { silent = true; view.dispatch(taking(view.state, edits, marks)); silent = false }
        else { const s = stateOf(key, text); states.set(key, s.update(taking(s, edits, marks)).state) }
      },
      marks(key) { const s = key === documentKey ? view.state : states.get(key); return s ? outsideMarks(s) : [] },
      count(key) { const s = key === documentKey ? view.state : states.get(key), n = {taken: 0, both: 0}; if (s) for (const p of s.field(places)) n[p.kind]++; return n },
      // what waits for a choice, told by its two versions: whether a place was seen is a question of which one it is, not of how many there are
      waiting(key) { return this.marks(key).filter(m => m.kind === "both").map(m => JSON.stringify([m.old, m.theirs])) },
      onChange(fn) { outsideFn = fn },
      next: kind => next(view, kind),
      keepAll: () => keep(view, p => p.kind === "taken"),
      keepMine(key) {
        const both = p => p.kind === "both"
        if (key === documentKey) keep(view, both)
        else if (states.has(key)) { const s = states.get(key); states.set(key, s.update(keeping(s, both)).state) }
      },
      putAllBack: () => putAllBack(view),
    },
    lineCount: () => view.state.doc.lines,
    composing: () => view.composing,
    refreshInline: () => view.dispatch({}), // re-read the style without changing the selection or undo history
    setInline: experimental ? blocks => view.dispatch({effects: setInline.of(blocks)}) : null,
    focus: () => view.focus(),
  }
}
