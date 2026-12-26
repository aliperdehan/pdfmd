// TOGETHER. The text and the live view beside it scroll as one. A place is a line of the text with a fraction: 12.5 is the middle of line 12, Infinity the end.
// The side that a person moves leads: the one the wheel or the finger is over, the text while its caret moves. The other one follows and never leads back.
// `blocks`: [{node, lines: [first, last]}], the blocks of the view in the order of the document.
(function () {
  "use strict";
  const EDGE = 1;                        // a pixel: positions are rounded
  const atEnd = box => box.scrollTop + box.clientHeight >= box.scrollHeight - EDGE;
  const fits = box => box.scrollHeight <= box.clientHeight + EDGE;

  // The view, moved so that a place is at its top.
  function show(view, blocks, place) {
    if (place === Infinity) { view.scrollTop = view.scrollHeight; return; }
    let at = null;
    for (const b of blocks) if (b.lines[0] <= place && (!at || b.lines[0] >= at.lines[0])) at = b;
    if (place <= 1 || !at) { view.scrollTop = 0; return; }
    const r = at.node.getBoundingClientRect(), [a, end] = at.lines;
    view.scrollTop += r.top - view.getBoundingClientRect().top + r.height * Math.min(1, (place - a) / (end - a + 1));
  }
  // The place that is at the top of the view; null: it has no blocks.
  function placeOf(view, blocks) {
    if (!blocks.length) return null;
    if (view.scrollTop <= 0) return 1;
    if (atEnd(view)) return Infinity;
    const top = view.getBoundingClientRect().top; let at = null, box = null;
    for (const b of blocks) { const r = b.node.getBoundingClientRect(); if (r.height && r.top <= top + EDGE) { at = b; box = r; } }
    return at ? at.lines[0] + Math.min(1, Math.max(0, (top - box.top) / box.height)) * (at.lines[1] - at.lines[0] + 1) : 1;
  }

  // {view, text: the element of the editor, editor(), blocks(), on(): whether they scroll together now}
  function start({ view, text, editor, blocks, on }) {
    let leads = "text", waits = false;
    const follow = () => {
      if (!leads || !on()) return;
      if (leads === "text") { const place = editor().topPlace(); if (place !== null) show(view, blocks(), place); return; }
      const place = fits(view) ? null : placeOf(view, blocks()); if (place !== null) editor().showPlace(place);
    };
    const soon = () => { if (!waits) { waits = true; const run = () => { waits = false; follow(); }; if (document.hidden) setTimeout(run); else requestAnimationFrame(run); } };      // a page out of sight gets no frames
    for (const [box, side] of [[text, "text"], [view, "view"]])
      for (const kind of ["wheel", "touchstart", "pointerdown", "keydown"]) box.addEventListener(kind, () => { leads = side; }, { capture: true, passive: true });
    view.addEventListener("scroll", () => { if (leads === "view") soon(); }, { passive: true });
    view.addEventListener("load", () => { if (leads === "text") soon(); }, true);          // a picture came in: what stands under it moved
    return {
      textScrolled() { if (leads === "text") soon(); },
      caretMoved() { leads = "text"; },
      rest() { leads = ""; },                       // both stay where they are until one is moved
      followText() { leads = "text"; soon(); },
    };
  }
  window.AppTogether = { show, placeOf, start };
})();
