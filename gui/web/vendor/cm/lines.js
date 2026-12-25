// A press on a line number selects its line, a drag goes on over the lines, and a press with Shift takes the selection on to that line (the Mac's
// editor does the same, LineNumbers.swift). A folded place counts as the one line it is shown as.
const SCROLL_MS = 100       // held above or below the text, the pointer scrolls it by its distance from the edge in this time
const blockAt = (view, y) => view.lineBlockAtHeight(y - view.documentTop)

// from the line that is held to the one under the pointer; the end that moves is the head
function span(doc, held, now) {
  const end = block => Math.min(block.to + 1, doc.length)
  return now.from < held.from ? {anchor: end(held), head: now.from} : {anchor: held.from, head: end(now)}
}

export function pressLine(view, line, event) {
  if (event.button) return false
  const doc = view.state.doc, page = view.dom.ownerDocument, box = view.scrollDOM, {anchor, head} = view.state.selection.main
  const held = event.shiftKey ? view.lineBlockAt(anchor > head ? anchor - 1 : anchor) : line
  let y = event.clientY, frame = 0, before = 0
  const take = now => {
    const s = span(doc, held, now), was = view.state.selection
    if (was.ranges.length > 1 || was.main.anchor !== s.anchor || was.main.head !== s.head) view.dispatch({selection: s, userEvent: "select.pointer"})
  }
  const stop = () => { cancelAnimationFrame(frame); page.removeEventListener("mousemove", move); page.removeEventListener("mouseup", stop) }
  const scroll = time => {
    const {top, bottom} = box.getBoundingClientRect(), over = y < top ? y - top : y > bottom ? y - bottom : 0
    frame = 0
    if (view.state.doc !== doc) return stop()          // another program's change, or another tab: these lines are gone
    if (!over) return
    box.scrollTop += over * (time - before) / SCROLL_MS
    before = time
    take(blockAt(view, y)); frame = requestAnimationFrame(scroll)
  }
  const move = e => {
    if (!(e.buttons & 1) || view.state.doc !== doc) return stop()
    y = e.clientY
    take(blockAt(view, y))
    if (!frame) { before = performance.now(); frame = requestAnimationFrame(scroll) }
  }
  page.addEventListener("mousemove", move); page.addEventListener("mouseup", stop)
  view.focus(); take(line)
  return true
}
