// The blocks of the live view stand in the editor in place of their source; the block with the caret stays source.
import { EditorView, Decoration, WidgetType, ViewPlugin } from "@codemirror/view"
import { places } from "./outside.js"
import { foldedRanges, syntaxTree } from "@codemirror/language"
import { StateField, StateEffect } from "@codemirror/state"
export const setFound = StateEffect.define()
export const setInline = StateEffect.define()
function position(view, box, e) {
  const from = view.posAtDOM(box),
    b = view.state.field(inline).blocks.find((b) => b.from === from)
  if (!b) return
  // the word under the pointer, looked for in the source of the block
  const r = document.caretRangeFromPoint?.(e.clientX, e.clientY),
    src = view.state.sliceDoc(b.from, b.to)
  let at = src.search(/[\p{L}\p{N}]/u)
  if (at < 0) at = 0
  if (r && r.startContainer.nodeType === 3) {
    const t = r.startContainer.data,
      off = r.startOffset
    let a = off
    while (a > 0 && /[\p{L}\p{N}]/u.test(t[a - 1])) a--
    let z = off
    while (z < t.length && /[\p{L}\p{N}]/u.test(t[z])) z++
    const word = t.slice(a, z)
    if (word) {
      const before = document.createRange()
      before.setStart(box, 0)
      before.setEnd(r.startContainer, a)
      const nth = before.toString().split(word).length - 1
      let i = -1
      for (let k = 0; k <= nth; k++) {
        const j = src.indexOf(word, i + 1)
        if (j < 0) break
        i = j
      }
      if (i >= 0) at = i + off - a
    }
  }
  return b.from + at
}
// The source and its result may have very different heights. Read the new
// caret after CodeMirror lays out the replacement, then adjust just this pane.
function keepLine(view, y) {
  const { doc, selection } = view.state
  view.dom.ownerDocument.defaultView.requestAnimationFrame(() =>
    view.requestMeasure({
      key: keepLine,
      read(v) {
        if (v.state.doc !== doc || !v.state.selection.eq(selection)) return 0
        const rect = v.coordsAtPos(selection.main.head)
        return rect ? (rect.top + rect.bottom) / 2 - y : 0
      },
      write(delta, v) {
        if (Math.abs(delta) > 0.5) v.scrollDOM.scrollTop += delta
      },
    }),
  )
}
// Leave the DOM under the pointer alone until mouseup. Only then let the
// selection open its blocks, so the next mousemove still sees rendered words.
function beginDrag(view, box, event) {
  if (event.button || event.target.closest("a")) return
  event.preventDefault()
  const doc = view.state.doc,
    root = view.dom.ownerDocument
  const start = position(view, box, event)
  if (start == null) return
  const anchor = event.shiftKey ? view.state.selection.main.anchor : start
  let head = start,
    tint = new Set()
  const controller = new AbortController()
  const options = { capture: true, signal: controller.signal }
  function clear() {
    controller.abort()
    for (const node of tint) node.classList.remove("inl-drag")
  }
  function move(e) {
    if (!box.isConnected || view.state.doc !== doc || !e.buttons) return clear()
    const hit = root.elementFromPoint(e.clientX, e.clientY)?.closest(".inl")
    const next =
      hit && view.contentDOM.contains(hit)
        ? position(view, hit, e)
        : view.posAtCoords({ x: e.clientX, y: e.clientY }, false)
    if (next == null || next === head) return
    head = next
    const lo = Math.min(anchor, head),
      hi = Math.max(anchor, head)
    const active = new Set()
    for (const node of view.contentDOM.querySelectorAll(".inl:not(.inl-under,.inl-generated)")) {
      const from = view.posAtDOM(node)
      const block = view.state.field(inline).blocks.find((b) => b.from === from)
      if (block && lo !== hi && from <= hi && block.to >= lo) {
        active.add(node)
        node.classList.add("inl-drag")
      }
    }
    for (const node of tint) if (!active.has(node)) node.classList.remove("inl-drag")
    tint = active
  }
  function release() {
    clear()
    if (!box.isConnected || view.state.doc !== doc) return
    view.dispatch({ selection: { anchor, head }, userEvent: "select.pointer" })
    view.focus()
    if (anchor === head) keepLine(view, event.clientY)
  }
  root.addEventListener("mousemove", move, options)
  root.addEventListener("mouseup", release, options)
  root.defaultView.addEventListener("blur", clear, options)
}
class Block extends WidgetType {
  constructor(node, kind) {
    super()
    this.node = node
    this.kind = kind
  }
  eq(o) {
    return o.kind === this.kind && o.node.isEqualNode(this.node)
  }
  toDOM(view) {
    const box = document.createElement("div")
    box.className = "inl inl-" + this.kind
    box.append(this.node.cloneNode(true))
    if (this.kind === "generated" || this.kind === "under") return box
    box.addEventListener("mousedown", (e) => beginDrag(view, box, e))
    return box
  }
  ignoreEvent() {
    return true
  }
}
const open = (state, b) => state.selection.ranges.some((r) => r.from <= b.to && r.to >= b.from)
// Find supplies sorted pairs of source offsets. Leave matching blocks open
// so the existing editor marks and replace actions use the exact same text.
function draw(state, blocks, hits) {
  const changes = state.field(places)
  let hit = 0,
    change = 0
  const out = []
  for (const b of blocks) {
    while (hit < hits.length && hits[hit + 1] <= b.from) hit += 2
    // Outside marks cover whole lines. A deletion can have zero width.
    while (change < changes.length && changes[change].to < b.from) change++
    const changed = change < changes.length && changes[change].from <= b.to
    const matched = hit < hits.length && hits[hit] < b.to
    if (b.kind === "generated")
      out.push(Decoration.widget({ widget: new Block(b.node, b.kind), block: true, side: 1 }).range(state.doc.length))
    else if (b.node && !changed && !matched && !open(state, b))
      out.push(Decoration.replace({ widget: new Block(b.node, b.kind), block: true }).range(b.from, b.to))
    else if (b.kind) {
      if (b.kind === "math" && b.node)
        out.push(Decoration.widget({ widget: new Block(b.node, "under"), block: true, side: 1 }).range(b.to))
      for (let at = b.from; at <= b.to; ) {
        const l = state.doc.lineAt(at)
        out.push(Decoration.line({ class: "src src-" + b.kind }).range(l.from))
        at = l.to + 1
      }
    }
  }
  return Decoration.set(out, true)
}
export const inline = StateField.define({
  create: () => ({ blocks: [], hits: [], deco: Decoration.none }),
  update(v, tr) {
    let hits = v.hits
    if (tr.docChanged && hits.length) hits = Array.from(hits, (pos, i) => tr.changes.mapPos(pos, i % 2 ? 1 : -1))
    let blocks = v.blocks,
      fresh = false
    if (tr.docChanged && blocks.length) {
      fresh = true
      blocks = blocks
        .filter((b) => b.kind !== "generated")
        .map((b) => {
          const touched = tr.changes.touchesRange(b.from, b.to)
          return {
            ...b,
            from: tr.changes.mapPos(b.from, touched ? -1 : 1),
            to: tr.changes.mapPos(b.to, touched ? 1 : -1),
            node: touched ? null : b.node,
          }
        })
        .filter((b) => b.to >= b.from)
    }
    for (const e of tr.effects)
      if (e.is(setFound)) {
        fresh = true
        hits = e.value
      } else if (e.is(setInline)) {
        fresh = true
        const d = tr.state.doc
        blocks = e.value
          .filter((b) => b.kind === "generated" || b.b <= d.lines)
          .map((b) =>
            b.kind === "generated" ? b : { from: d.line(b.a).from, to: d.line(b.b).to, node: b.node, kind: b.kind },
          )
      }
    if (!fresh && !tr.selection && tr.startState.field(places) === tr.state.field(places)) return v
    return { blocks, hits, deco: draw(tr.state, blocks, hits) }
  },
  provide: (f) => EditorView.decorations.from(f, (v) => v.deco),
})
// Up and down go through every line of the text: a rendered block is opened, never jumped over.
export function step(dir) {
  return (view) => {
    const s = view.state.selection.main,
      d = view.state.doc,
      line = d.lineAt(s.head)
    if (!s.empty || !view.state.field(inline).blocks.length) return false
    const next = view.moveVertically(s, dir > 0),
      at = d.lineAt(next.head).number,
      want = line.number + dir
    if (
      at === line.number &&
      next.head !== s.head &&
      Math.abs(next.head - s.head) > 0 &&
      line.text &&
      next.head !== line.from &&
      next.head !== line.to
    )
      return false
    if (want < 1 || want > d.lines) return false
    const l = d.line(want)
    const anchor = l.from + Math.min(s.head - line.from, l.length)
    // Let CodeMirror cross folded sections as one visual line. Moving the
    // selection into a hidden line would unfold it as a side effect.
    let hidden = false
    foldedRanges(view.state).between(anchor, anchor, (from, to) => {
      if (from < anchor && anchor < to) hidden = true
    })
    if (hidden) return false
    const old = view.coordsAtPos(anchor),
      pane = view.scrollDOM.getBoundingClientRect()
    view.dispatch({
      selection: { anchor },
      scrollIntoView: true,
      userEvent: "select",
    })
    if (old && old.top >= pane.top && old.bottom <= pane.bottom) keepLine(view, (old.top + old.bottom) / 2)
    return true
  }
}

// In the open paragraph, heading, quote or list item only the element with the caret shows its marks; the others keep their looks. CodeMirror's own Markdown tree says what is what.
const LOOK = {
    StrongEmphasis: "font-weight:700",
    Emphasis: "font-style:italic",
    Strikethrough: "text-decoration:line-through",
  },
  hide = Decoration.replace({}),
  dim = Decoration.mark({ class: "inl-dim" })
const TEXT = new Set(["p", "h1", "h2", "h3", "list"])
function soft(view) {
  const out = [],
    { state } = view,
    s = state.selection.main,
    { blocks } = state.field(inline)
  for (const b of blocks)
    if (TEXT.has(b.kind) && open(state, b))
      syntaxTree(state).iterate({
        from: b.from,
        to: b.to,
        enter(n) {
          if (n.from < b.from || n.to > b.to) return
          const all = document.body.classList.contains("inlineWhole"),
            near = all || (s.from <= n.to && s.to >= n.from)
          if (LOOK[n.name]) out.push(Decoration.mark({ attributes: { style: LOOK[n.name] } }).range(n.from, n.to))
          if (n.name === "InlineCode") out.push(Decoration.mark({ class: "inl-code" }).range(n.from, n.to))
          if (n.name === "Link") {
            const marks = n.node.getChildren("LinkMark")
            if (marks.length > 2) {
              out.push(Decoration.mark({ class: "inl-link" }).range(marks[0].to, marks[1].from))
              if (!near) {
                out.push(hide.range(marks[0].from, marks[0].to), hide.range(marks[1].from, n.to))
              } else out.push(dim.range(marks[0].from, marks[0].to), dim.range(marks[1].from, n.to))
            }
            return false
          }
          if (/^(EmphasisMark|CodeMark|StrikethroughMark)$/.test(n.name)) {
            const up = n.node.parent,
              in_ = all || (s.from <= up.to && s.to >= up.from)
            out.push((in_ ? dim : hide).range(n.from, n.to))
          }
          if (n.name === "HeaderMark" || n.name === "QuoteMark") out.push(dim.range(n.from, n.to))
        },
      })
  return Decoration.set(out, true)
}
export const softMarks = ViewPlugin.fromClass(
  class {
    constructor(v) {
      this.decorations = soft(v)
    }
    update(u) {
      if (u.docChanged || u.selectionSet || u.transactions.length || syntaxTree(u.startState) !== syntaxTree(u.state))
        this.decorations = soft(u.view)
    }
  },
  { decorations: (v) => v.decorations },
)
