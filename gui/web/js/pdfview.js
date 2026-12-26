// A PDF OF THE PROJECT, with a highlighter, a pen and an eraser. pdf.js (vendor/pdfjs) opens the file, draws the pages and writes the marks; the tools
// are the page's own. Marks are kept in the PDF's units (js/marks.js) and lie over a page as an SVG until the file is opened anew. The PDF's own bytes
// never change: a save sends what pdf.js adds after them (PUT /api/pdf).
(function (root) {
  "use strict";
  const NS = "http://www.w3.org/2000/svg", ENTRY = "pdfjs_internal_editor_", UNIT = 96 / 72;             // pdf.js's own name for a new annotation; CSS pixels in a point
  const ZOOMS = [.25, .33, .5, .67, .75, .9, 1, 1.1, 1.25, 1.5, 1.75, 2, 2.5, 3, 4], MOST_PIXELS = 2 ** 24, SMOOTH = .35;       // 2 ** 24: Safari draws no larger canvas; SMOOTH: points
  const el = (tag, props = {}, ...kids) => { const e = Object.assign(document.createElement(tag), props); e.append(...kids); return e; };
  const svg = (tag, attrs) => { const e = document.createElementNS(NS, tag); for (const k in attrs) e.setAttribute(k, attrs[k]); return e; };
  const icon = name => el("i", { className: "i i-" + name });
  const script = src => new Promise((ok, no) => { const s = el("script", { src }); s.onload = ok; s.onerror = () => no(new Error(src + " is missing")); document.head.append(s); });
  let library = null;
  const load = () => library ||= (async () => {
    const at = name => new URL("vendor/pdfjs/" + name, document.baseURI).href;
    await script(at("pdf.js")); if (location.protocol === "file:") await script(at("pdf.worker.js"));        // a page from the disk may start no worker: the same code runs in the page then
    root.pdfjs.GlobalWorkerOptions.workerSrc = at("pdf.worker.js"); return root.pdfjs;
  })().catch(e => { library = null; throw e; });
  const base64 = bytes => { let s = ""; for (let i = 0; i < bytes.length; i += 32768) s += String.fromCharCode.apply(null, bytes.subarray(i, i + 32768)); return btoa(s); };
  const colours = text => text.split(",").map(s => s.trim()).filter(s => /^#[0-9a-f]{6}$/i.test(s));
  const TOOLS = [["select", "Select text; a click on a mark chooses it, to drag it elsewhere or to delete it", "cursor"], ["highlight", "Highlighter: over text it follows the letters, elsewhere it paints", "highlighter"], ["pen", "Pen", "pen"], ["eraser", "Eraser: takes every mark it touches", "eraser"]];

  // `o`: {path, bytes(): Promise<Uint8Array>, api, store, setting, toast, changed(): the tab's dot and the like, openCopy(path)}
  function open(o) {
    const num = k => +o.setting(k), pages = [], done = [], marks = new Map(), gone = new Map(), known = new Map();
    let doc = null, first = null, state = null, scale = 0, fit = true, tool = "select", saved = null, saving = null, timer = 0, count = 0, closed = false, failed = "";
    const list = el("div", { className: "pdfPages", tabIndex: 0 }), wait = el("div", { className: "empty", textContent: "Opening " + o.path + "…" }), says = el("div", { className: "pdfSays" });
    says.hidden = true;
    const bar = el("div", { className: "pdfBar" }), search = el("div", { className: "pdfFind", hidden: true }), box = el("div", { className: "pdfBox" }, bar, search, says, el("div", { className: "pdfBody" }, list, wait));
    const top = () => done[done.length - 1] || null, dirty = () => top() !== saved, canMark = () => !!(state && !state.madeFrom && doc);

    // ---- the bar ----
    const buttons = {}, swatches = el("span", { className: "swatches" }), undoBtn = button("undo", "Undo the last mark", () => undo());
    const zoomSays = el("button", { type: "button", className: "zoom", title: "Fit the width", onclick: () => { fit = true; resize(); } }), pageSays = el("button", { type: "button", className: "dim small pageNo", title: "Go to a page", onclick: () => askPage() });
    // Back and Forward, there once a link was followed: over the pages, for in the bar they would push it into a second line.
    const wasBtn = button("left", "Back", () => travel(-1)), wasSays = el("span", {}), onwardBtn = button("right", "Forward", () => travel(1)), way_ = el("div", { className: "pdfWay", hidden: true }, wasBtn, onwardBtn); wasBtn.append(wasSays);
    function button(name, title, run) { const b = el("button", { type: "button", title, onclick: run }, icon(name)); b.setAttribute("aria-label", title); return b; }
    const seg = el("span", { className: "seg" }, ...TOOLS.map(([id, title, name]) => { const b = buttons[id] = button(name, title, () => setTool(id)); return b; }));
    bar.append(seg, swatches, undoBtn, el("span", { className: "zooms" }, pageSays, button("minus", "Smaller", () => step(-1)), zoomSays, button("plus", "Larger", () => step(1))));
    const palette = t => colours(o.setting(t === "pen" ? "pdfPenColors" : "pdfHighlightColors"));
    const colourOf = t => { const all = palette(t), kept = o.store.get("pdf.colour." + t, ""); return all.includes(kept) ? kept : all[0] || "#ffd60a"; };
    function showBar() {
      const paints = tool === "highlight" || tool === "pen", t = tool === "pen" ? "pen" : "highlight";
      for (const id in buttons) { buttons[id].classList.toggle("on", id === tool); buttons[id].setAttribute("aria-pressed", id === tool); buttons[id].disabled = id !== "select" && !canMark(); }
      swatches.replaceChildren(...palette(t).map(c => { const b = el("button", { type: "button", title: "Colour " + c, disabled: !paints, onclick: () => { o.store.set("pdf.colour." + t, c); showBar(); } }, el("i", {})); b.firstChild.style.background = c; b.classList.toggle("on", paints && c === colourOf(t)); return b; }));
      undoBtn.disabled = !done.length || !canMark(); for (const b of zoomSays.parentNode.querySelectorAll("button")) b.disabled = !scale; zoomSays.textContent = scale ? Math.round(100 * scale / UNIT) + " %" : ""; list.dataset.tool = tool;
    }
    function setTool(id) { choose(null); tool = id !== "select" && !canMark() ? "select" : id; showBar(); }
    // One line above the pages: why this PDF takes no marks, or what became of them.
    function say(words, ...more) { says.hidden = !words; says.replaceChildren(...(words ? [el("span", {}, words), ...more] : [])); }
    const act = (label, run) => el("button", { type: "button", className: "btn", textContent: label, onclick: run });
    function explain() {
      if (state && state.madeFrom) say(`${state.madeFrom} makes this PDF, and its next build would take your marks away.`, act("Mark Up a Copy", async () => { try { o.openCopy((await o.api.copyPdf(o.path)).path); } catch (e) { o.toast(e.message, 4500); } })); else say("");
    }

    // ---- the pages ----
    // The pages in the window, and one window's height above and below it, are drawn; the others only have their size.
    let near = new Set();
    function nearby() {
      if (!pages.length || closed) return;
      const h = list.clientHeight, from = list.scrollTop - h, to = list.scrollTop + 2 * h, i = current(), now = new Set([pages[i]]);
      for (let k = i - 1; k >= 0 && pages[k].box.offsetTop + pages[k].box.offsetHeight > from; k--) now.add(pages[k]);
      for (let k = i + 1; k < pages.length && pages[k].box.offsetTop < to; k++) now.add(pages[k]);
      const left = [...near].filter(p => !now.has(p)); near = now; left.forEach(drop); near.forEach(draw);
    }
    function size(p) { const v = p.view || first; p.box.style.width = v.width * scale + "px"; p.box.style.height = v.height * scale + "px"; p.box.style.setProperty("--total-scale-factor", scale); p.box.style.setProperty("--scale-factor", scale); }
    function widest() { return Math.max(first.width, ...pages.map(p => (p.view ? p.view.width : 0))); }
    // `hold` = a point of the window that stays over the same place of its page (the pointer, while a wheel zooms); without it the page's own place stays.
    function resize(hold) {
      if (!doc || !list.clientWidth) return;
      const begins = !scale;                               // no page has a size yet, so there is no place to keep
      if (fit) { const s = getComputedStyle(list); scale = Math.max(.1, (list.clientWidth - 1 - parseFloat(s.paddingLeft) - parseFloat(s.paddingRight)) / widest()); }      // clientWidth is rounded, up as well: a part of a pixel too much would bring a scroll bar
      const at = begins ? null : pages[current()], was = at ? (list.scrollTop - at.box.offsetTop) / (at.box.offsetHeight || 1) : 0;
      const under = hold && (pages.find(p => p.box.getBoundingClientRect().bottom >= hold.y) || at), r = under?.box.getBoundingClientRect(), x = r && (hold.x - r.left) / r.width, y = r && (hold.y - r.top) / r.height;
      pages.forEach(size);
      if (r) { const n = under.box.getBoundingClientRect(); list.scrollTop += n.top + y * n.height - hold.y; list.scrollLeft += n.left + x * n.width - hold.x; }
      else if (at) list.scrollTop = at.box.offsetTop + was * at.box.offsetHeight;
      showBar(); clearTimeout(resize.t); resize.t = setTimeout(nearby, 120);
    }
    function step(by, hold) { if (!by) { fit = false; scale = UNIT; resize(); return; } const now = scale / UNIT, next = by > 0 ? ZOOMS.find(z => z > now * 1.01) : [...ZOOMS].reverse().find(z => z < now * .99); if (next) { fit = false; scale = next * UNIT; resize(hold); } }
    // The page in the middle of the window. After a jump it is the page that was asked for, though less of it may be seen than of the next one, until the pages are moved.
    let jumped = null; const jump = (i, top) => { list.scrollTop = top; jumped = { i, top: list.scrollTop }; showPage(); };
    function current() { if (jumped && jumped.top === list.scrollTop && pages[jumped.i]) return jumped.i; const mid = list.scrollTop + list.clientHeight / 2; let a = 0, b = pages.length - 1; while (a < b) { const m = (a + b + 1) >> 1; if (pages[m].box.offsetTop <= mid) a = m; else b = m - 1; } return a; }
    const showPage = () => { pageSays.textContent = pages.length ? `${current() + 1} / ${pages.length}` : ""; };
    // The page's number becomes a field: Enter goes there, Esc or a click elsewhere leaves it.
    function askPage() {
      if (!pages.length || !pageSays.isConnected) return;
      const field = el("input", { type: "text", className: "pageNo", value: current() + 1, inputMode: "numeric" }), back = () => { if (field.isConnected) field.replaceWith(pageSays); showPage(); };
      field.setAttribute("aria-label", `Page, 1 to ${pages.length}`); pageSays.replaceWith(field); field.select(); field.onblur = back;
      field.onkeydown = e => { if (e.key !== "Enter" && e.key !== "Escape") return; e.preventDefault(); e.stopPropagation(); const n = parseInt(field.value, 10); list.focus({ preventScroll: true }); back(); if (e.key === "Enter" && n) { const i = Math.min(pages.length, Math.max(1, n)) - 1; leave(); jump(i, pages[i].box.offsetTop - 12); } };
    }
    function drop(p) { p.task?.cancel(); p.task = null; p.drawn = 0; p.canvas?.remove(); p.canvas = null; p.words?.cancel(); p.words = null; p.text.replaceChildren(); p.links.replaceChildren(); p.found.replaceChildren(); p.blank = null; }
    // pdf.js leaves out of the drawing what its storage calls deleted: that is how an erased mark of the file goes from the page. It is read when the
    // drawing (or the saving) starts, so it holds only what that one is to know.
    function tell(entries) { const s = doc.annotationStorage; for (const [k] of [...s]) s.remove(k); entries.forEach((e, i) => s.setValue(ENTRY + i, e)); }
    const deletions = page => [...gone.values()].filter(m => page == null || m.page === page).map(m => ({ deleted: true, id: m.file, pageIndex: m.page, popupRef: m.popup }));
    async function draw(p) {
      if (!near.has(p) || !box.isConnected || closed) return;
      const want = scale * (root.devicePixelRatio || 1), key = want + "/" + deletions(p.index).length; if (p.drawn === key) return;
      p.drawn = key; p.task?.cancel();
      try {
        if (!p.page) { p.page = await doc.getPage(p.index + 1); p.view = p.page.getViewport({ scale: 1 }); size(p); overlay(p); }
        if (p.drawn !== key) return;
        const v = p.page.getViewport({ scale }), k = Math.min(want / scale, Math.sqrt(MOST_PIXELS / (v.width * v.height))), canvas = el("canvas", { width: Math.floor(v.width * k), height: Math.floor(v.height * k) });
        tell(deletions(p.index));
        const task = p.task = p.page.render({ canvas, viewport: v, transform: k === 1 ? null : [k, 0, 0, k, 0, 0], annotationMode: root.pdfjs.AnnotationMode.ENABLE_STORAGE });
        await task.promise; if (p.drawn !== key) return;
        p.canvas?.remove(); p.canvas = canvas; p.box.prepend(canvas); p.shown = new Set(gone.keys()); overlay(p);
        if (!p.words) { p.words = new root.pdfjs.TextLayer({ textContentSource: p.page.streamTextContent(), container: p.text, viewport: p.page.getViewport({ scale: 1 }) }); await p.words.render(); p.text.append(p.blank = el("div", { className: "blank" })); showFound(p); await own(p); }
      } catch (e) { if (p.drawn === key) p.drawn = 0; if (!/Cancel|Abort/.test(e.name || "")) console.warn(e); }
    }
    // What the file has on this page already: its marks, for the eraser, and its links.
    async function own(p) {
      const all = await p.page.getAnnotations(); if (closed) return;
      if (!known.has(p.index)) known.set(p.index, all.map(a => root.AppMarks.fromFile(a, p.index)).filter(Boolean));
      p.links.replaceChildren(...all.filter(a => a.subtype === "Link" && (a.url || a.dest)).map(a => {
        const [x, y] = p.view.convertToViewportPoint(a.rect[0], a.rect[3]), [u, w] = p.view.convertToViewportPoint(a.rect[2], a.rect[1]), n = el("a", a.url ? { href: a.url, target: "_blank", rel: "noopener noreferrer", title: a.url } : { href: "#", onclick: e => { e.preventDefault(); go(a.dest); } });
        Object.assign(n.style, { left: 100 * Math.min(x, u) / p.view.width + "%", top: 100 * Math.min(y, w) / p.view.height + "%", width: 100 * Math.abs(u - x) / p.view.width + "%", height: 100 * Math.abs(w - y) / p.view.height + "%" }); return n;
      }));
    }
    // Where the person was before a link or a page's number took them away, and the way back: page, and the place in it as a part of its height.
    const behind = [], ahead = [], here = () => { const i = current(), b = pages[i].box; return { i, y: (list.scrollTop - b.offsetTop) / (b.offsetHeight || 1) }; };
    function showWay() {
      if (!way_.parentNode) list.parentNode.append(way_); const to = behind.at(-1); way_.hidden = !to && !ahead.length; wasBtn.hidden = !to; onwardBtn.hidden = !ahead.length;
      wasSays.textContent = to ? "Back to Page " + (to.i + 1) : ""; onwardBtn.title = ahead.length ? "Forward to Page " + (ahead.at(-1).i + 1) : "Forward"; wasBtn.setAttribute("aria-label", wasSays.textContent || "Back"); onwardBtn.setAttribute("aria-label", onwardBtn.title);
    }
    function leave() { behind.push(here()); ahead.length = 0; showWay(); }
    function travel(by) { const from = by < 0 ? behind : ahead, to = from.pop(); if (!to) return; (by < 0 ? ahead : behind).push(here()); const b = pages[to.i].box; jump(to.i, b.offsetTop + to.y * b.offsetHeight); showWay(); }
    async function go(dest) {
      const to = typeof dest === "string" ? await doc.getDestination(dest) : dest; if (!to) return;
      const index = typeof to[0] === "object" ? await doc.getPageIndex(to[0]) : +to[0], p = pages[index]; if (!p) return;
      // a page far away has not been read yet: without its size the place in it is not known
      const kind = to[1]?.name, [x, y] = kind === "XYZ" ? [to[2], to[3]] : /^FitB?H$/.test(kind) ? [0, to[2]] : kind === "FitR" ? [to[2], to[5]] : [], view = typeof y === "number" ? (p.page || await doc.getPage(index + 1)).getViewport({ scale: 1 }) : null; if (closed) return;
      leave(); jump(index, p.box.offsetTop - 12 + (view ? Math.max(0, view.convertToViewportPoint(x || 0, y)[1] * scale) : 0));
    }

    // ---- finding words (js/pdffind.js) ----
    // The pages are read one after the other, from the one in the window on; what is found stands over the page's text once that is there.
    const texts = [], what = el("input", { type: "text", placeholder: "Find in this PDF", autocomplete: "off", spellcheck: false }), foundSays = el("span", { className: "dim" }); let hits = [], at = -1, turn = 0, sought = "", reading = false;
    what.setAttribute("aria-label", "Find in this PDF"); foundSays.setAttribute("role", "status");
    const backBtn = sign("\u2039", "Previous match", () => next(-1)), onBtn = sign("\u203A", "Next match", () => next(1)); search.append(what, foundSays, backBtn, onBtn, sign("\u2715", "Close (Esc)", () => endFind()));
    function sign(text, title, run) { const b = el("button", { type: "button", textContent: text, title, onclick: run }); b.setAttribute("aria-label", title); return b; }
    what.oninput = () => look(); what.onkeydown = e => { if (e.key === "Enter") { e.preventDefault(); next(e.shiftKey ? -1 : 1); } else if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); endFind(); } };
    async function textOf(i) { if (!texts[i]) { const page = await doc.getPage(i + 1), t = await page.getTextContent(); texts[i] = t.items.filter(n => n.str !== undefined).map(n => ({ str: n.str, hasEOL: n.hasEOL, x: n.transform[4], y: n.transform[5] })); } return texts[i]; }
    function find(words) { if (!doc) return; search.hidden = false; if (words) what.value = words.replace(/\s+/g, " ").trim(); what.focus(); what.select(); if (what.value !== sought) look(); else { near.forEach(showFound); sayFound(); } }
    function endFind() { turn++; reading = false; search.hidden = true; sought = ""; hits = []; at = -1; near.forEach(showFound); list.focus({ preventScroll: true }); }
    function sayFound() {
      foundSays.textContent = !sought.trim() ? "" : at >= 0 ? `${at + 1} of ${hits.length}${reading ? "…" : ""}` : reading ? "Looking…" : texts.some(t => t?.some(n => n.str.trim())) ? "Not found" : "This PDF has no text, only pictures"; backBtn.disabled = onBtn.disabled = !hits.length;
    }
    async function look() {
      const mine = ++turn, begin = current(); sought = what.value; hits = []; at = -1; reading = !!sought.trim(); near.forEach(showFound); sayFound(); if (!reading) return;
      try {
        for (let k = 0; k < pages.length; k++) {
          const i = (begin + k) % pages.length, t = texts[i] || await textOf(i); if (mine !== turn || closed) return;
          const here = root.AppPdfFind.all(t, sought).map(m => ({ page: i, m })); if (!here.length) continue;
          const shown = hits[at], place = hits.findIndex(h => h.page > i); hits.splice(place < 0 ? hits.length : place, 0, ...here); at = shown ? hits.indexOf(shown) : hits.indexOf(here[0]);
          if (!shown) reveal(); if (near.has(pages[i])) showFound(pages[i]); sayFound();
        }
      } catch (e) { if (mine === turn && !closed) o.toast("The text of this PDF cannot be read: " + (e.message || e), 4500); }
      if (mine === turn) { reading = false; sayFound(); }
    }
    function next(by) { if (search.hidden) { find(); return; } if (!hits.length) return; at = (at + by + hits.length) % hits.length; reveal(); near.forEach(showFound); sayFound(); }
    // The match that is on: in the window already, or its line a third below the window's upper edge.
    async function reveal() {
      const h = hits[at], p = pages[h.page]; if (!p.view) { p.page = await doc.getPage(h.page + 1); p.view = p.page.getViewport({ scale: 1 }); size(p); overlay(p); if (hits[at] !== h || closed) return; }
      const n = texts[h.page][h.m[0]], [x, y] = p.view.convertToViewportPoint(n.x, n.y), top = p.box.offsetTop + y * scale, left = p.box.offsetLeft + x * scale;
      if (top < list.scrollTop + 40 || top > list.scrollTop + list.clientHeight - 24) list.scrollTop = top - list.clientHeight / 3;
      if (left < list.scrollLeft || left > list.scrollLeft + list.clientWidth - 40) list.scrollLeft = left - list.clientWidth / 3;
    }
    function showFound(p) {
      const divs = p.words?.textDivs, own = divs?.length && !search.hidden ? hits.filter(h => h.page === p.index) : [], r = own.length && p.box.getBoundingClientRect(); p.found.replaceChildren();
      for (const h of own) {
        const [i, a, j, b] = h.m;
        for (let k = i; k <= j; k++) {
          const t = divs[k]?.firstChild; if (!t || t.nodeType !== 3) continue;
          const range = document.createRange(); range.setStart(t, k === i ? Math.min(a, t.length) : 0); range.setEnd(t, k === j ? Math.min(b, t.length) : t.length);
          for (const q of range.getClientRects()) if (q.width) { const n = el("i", { className: h === hits[at] ? "now" : "" }); Object.assign(n.style, { left: 100 * (q.left - r.left) / r.width + "%", top: 100 * (q.top - r.top) / r.height + "%", width: 100 * q.width / r.width + "%", height: 100 * q.height / r.height + "%" }); p.found.append(n); }
        }
      }
    }

    // ---- selecting text ----
    // The pieces of a page's text lie apart from each other, and between them the browser takes the nearest one in the file's order, often the page's last. So while the
    // text is selected an empty box fills the page, right behind (or before) the piece where the selection ends: over blank paper the end stays there. (After pdf.js's viewer.)
    let held = false, before = null; const restful = () => { held = false; before = null; for (const p of near) if (p.blank) { p.text.append(p.blank); p.text.classList.remove("selecting"); } };
    const gecko = /Firefox\//.test(navigator.userAgent);          // Firefox needs the box, but not that it moves
    function selecting() {
      const s = root.getSelection(); if (!held || !s?.rangeCount) return;
      const range = s.getRangeAt(0); for (const p of near) if (p.blank) p.text.classList.toggle("selecting", range.intersectsNode(p.text));
      if (gecko) return;
      const start = before && (range.compareBoundaryPoints(Range.END_TO_END, before) === 0 || range.compareBoundaryPoints(Range.START_TO_END, before) === 0);          // the end that moves is the first one
      let at = start ? range.startContainer : range.endContainer; if (at.nodeType === 3) at = at.parentNode;
      if (!start && range.endOffset === 0) do { while (!at.previousSibling) { at = at.parentNode; if (!at || !list.contains(at)) return; } at = at.previousSibling; } while (!at.childNodes.length);
      const p = pages.find(x => x.blank && x.text !== at && x.text.contains(at)); if (p && at !== p.blank) at.parentNode.insertBefore(p.blank, start ? at : at.nextSibling);
      before = range.cloneRange();
    }
    list.addEventListener("pointerdown", e => { if (!e.button && e.target.closest?.(".textLayer")) { held = true; before = null; } });
    document.addEventListener("selectionchange", selecting); document.addEventListener("pointerup", restful); document.addEventListener("pointercancel", restful);

    // ---- the marks over a page ----
    let way = null;
    function shape(m) {
      if (m.quads) return m.quads.map(([x0, y0, x1, y1]) => svg("rect", { x: x0, y: y0, width: x1 - x0, height: y1 - y0, fill: m.color, "fill-opacity": m.opacity, class: "over" }));
      const [s] = m.strokes, d = "M" + s[0] + (s.length === 1 ? "l0 0" : m.kind === "pen" ? root.AppMarks.curve(s).map(c => "C" + c).join("") : s.slice(1).map(q => "L" + q).join(""));
      return [svg("path", { d, fill: "none", stroke: m.color, "stroke-width": m.width, "stroke-opacity": m.opacity, "stroke-linecap": "round", "stroke-linejoin": "round", ...(m.kind === "marker" ? { class: "over" } : {}) })];
    }
    function overlay(p) {
      if (!p.view) return;
      p.over.setAttribute("viewBox", `0 0 ${p.view.width} ${p.view.height}`); p.group.setAttribute("transform", `matrix(${p.view.transform})`);
      p.group.replaceChildren(...[...marks.values()].filter(m => m.page === p.index).flatMap(shape));
      if (chosen && chosen.page === p.index && !way?.moves) { const [x0, y0, x1, y1] = frame(chosen); p.group.append(svg("rect", { x: x0, y: y0, width: x1 - x0, height: y1 - y0, class: "chosen", "vector-effect": "non-scaling-stroke" })); }
    }
    // The mark a click with the arrow has chosen: a frame round it, to drag it by; Delete takes it away.
    let chosen = null; const near_ = () => num("pdfEraserSize") / 4, frame = m => { const b = root.AppMarks.bounds(m), k = near_(); return [b[0] - k, b[1] - k, b[2] + k, b[3] + k]; };
    const inside = (p, at) => { if (!chosen || chosen.page !== p.index) return false; const b = frame(chosen); return at[0] >= b[0] && at[0] <= b[2] && at[1] >= b[1] && at[1] <= b[3]; };
    function choose(m) { if (m === chosen) return; const was = chosen; chosen = m; for (const x of new Set([was, m])) if (x) overlay(pages[x.page]); if (!m) delete list.dataset.grab; }
    const there = p => [...(known.get(p.index) || []).filter(m => !gone.has(m.file)), ...[...marks.values()].filter(m => m.page === p.index)];
    function change(add, drop_, back) {
      if (drop_.includes(chosen)) choose(null);
      for (const m of drop_) if (m.file) gone.set(m.file, m); else marks.delete(m.id);
      for (const m of add) if (m.file) gone.delete(m.file); else marks.set(m.id ||= ++count, m);
      if (!back) done.push({ add, drop: drop_ });
      for (const i of new Set([...add, ...drop_].map(m => m.page))) { overlay(pages[i]); draw(pages[i]); }
      showBar(); o.changed(); soon();
    }
    function undo() { const last = done.pop(); if (last) change(last.drop, last.add, true); }

    // ---- the tools ----
    const pageOf = e => { const n = e.target.closest?.(".pdfPage"); return n && list.contains(n) ? pages[+n.dataset.page] : null; };
    const point = (p, e) => { const r = p.box.getBoundingClientRect(); return p.view.convertToPdfPoint((e.clientX - r.left) / r.width * p.view.width, (e.clientY - r.top) / r.height * p.view.height); };
    list.addEventListener("pointerdown", e => {
      if (e.button || !e.isPrimary) return;
      const p = pageOf(e); if (!p || !p.view) { choose(null); return; }
      if (tool === "select") {
        if (!canMark()) return; const at = point(p, e);
        if (inside(p, at) && root.AppMarks.movable(chosen)) { e.preventDefault(); root.getSelection()?.removeAllRanges(); list.focus({ preventScroll: true }); try { list.setPointerCapture(e.pointerId); } catch { /* gone already */ } way = { p, moves: chosen, from: at }; }
        else way = { p, click: at, x: e.clientX, y: e.clientY, link: !!e.target.closest("a") };          // a click chooses; a drag selects the text, as ever
        return;
      }
      if (tool === "highlight" && e.target.closest(".textLayer span")) { way = { text: true }; return; }           // the browser selects, and the selection becomes the mark
      e.preventDefault(); root.getSelection()?.removeAllRanges(); list.focus({ preventScroll: true }); try { list.setPointerCapture(e.pointerId); } catch { /* a pointer that is gone already */ }
      const at = point(p, e);
      if (tool === "eraser") { way = { p, last: at, taken: new Set() }; rub(at); return; }
      const pen = tool === "pen"; way = { p, mark: { page: p.index, kind: pen ? "pen" : "marker", color: colourOf(tool), opacity: pen ? 1 : num("pdfHighlightOpacity") / 100, width: num(pen ? "pdfPenWidth" : "pdfHighlightWidth"), strokes: [[at]] } };
      way.shape = shape(way.mark)[0]; p.group.append(way.shape);
    });
    list.addEventListener("pointermove", e => {
      if (!way && chosen) { const p = pageOf(e); if (p?.view && inside(p, point(p, e)) && root.AppMarks.movable(chosen)) list.dataset.grab = "1"; else delete list.dataset.grab; }
      if (!way || way.text || way.click) return;
      if (way.moves) { shift(way, point(way.p, e)); return; }
      for (const one of e.getCoalescedEvents?.().length ? e.getCoalescedEvents() : [e]) { const at = point(way.p, one); if (way.taken) rub(at); else way.mark.strokes[0].push(at); }
      if (way.mark) { const next = shape(way.mark)[0]; way.shape.replaceWith(next); way.shape = next; }
    });
    // While it is dragged the mark is out of the page, and what is seen is the new one.
    function shift(w, at) {
      const m = w.moves, by = [at[0] - w.from[0], at[1] - w.from[1]]; if (!w.next && Math.hypot(...by) * scale < 3) return;          // 3 pixels: a click that trembles moves nothing
      if (!w.next) { if (m.file) { gone.set(m.file, m); draw(w.p); } else marks.delete(m.id); }
      w.next = root.AppMarks.moved(m, by, w.p.view.viewBox); overlay(w.p); w.p.group.append(...shape(w.next));
    }
    // The marks an eraser touches go at once from the view and as one step from the PDF.
    function rub(at) {
      const { p, taken, last } = way, all = there(p);
      for (const m of all) if (!taken.has(m) && root.AppMarks.touches(m, last, at, num("pdfEraserSize") / 2)) { taken.add(m); if (!m.file) { marks.delete(m.id); overlay(p); } else { gone.set(m.file, m); draw(p); } }
      way.last = at;
    }
    function end(e) {
      const w = way; way = null; if (!w) return;
      if (w.text) { fromSelection(); return; }
      if (w.click) {
        if (e.type === "pointercancel" || w.link || Math.hypot(e.clientX - w.x, e.clientY - w.y) > 3 || root.getSelection()?.toString()) { choose(null); return; }
        const m = there(w.p).reverse().find(m => root.AppMarks.touches(m, w.click, w.click, near_())); choose(m || null); if (m) list.focus({ preventScroll: true }); return;
      }
      if (w.moves) {
        const m = w.moves; if (!w.next) return; if (m.file) gone.delete(m.file); else marks.set(m.id, m);
        if (e.type === "pointercancel") { overlay(w.p); draw(w.p); return; }
        change([w.next], [m]); choose(w.next); return;
      }
      if (w.taken) { if (w.taken.size) { for (const m of w.taken) if (!m.file) marks.set(m.id, m); change([], [...w.taken]); } return; }
      w.shape.remove(); if (e.type === "pointercancel") return;
      w.mark.strokes[0] = root.AppMarks.thin(w.mark.strokes[0], SMOOTH); change([w.mark], []);
    }
    list.addEventListener("pointerup", end); list.addEventListener("pointercancel", end);
    document.addEventListener("pointerup", outside); function outside() { if (way && way.text) end({ type: "pointerup" }); }          // a selection may end outside the pages
    function fromSelection() {
      const s = root.getSelection(); if (!s || s.isCollapsed || !s.rangeCount) return;
      const range = s.getRangeAt(0), add = [];
      for (const p of pages) {
        if (!p.words || !range.intersectsNode(p.text)) continue;
        const r = p.box.getBoundingClientRect(), k = p.view.width / r.width, rects = [];
        for (const n of p.text.querySelectorAll("span")) {
          if (n.children.length || !range.intersectsNode(n)) continue;
          const part = document.createRange(); part.selectNodeContents(n);
          if (range.compareBoundaryPoints(Range.START_TO_START, part) > 0) part.setStart(range.startContainer, range.startOffset);
          if (range.compareBoundaryPoints(Range.END_TO_END, part) < 0) part.setEnd(range.endContainer, range.endOffset);
          if (part.toString().trim()) for (const q of part.getClientRects()) {
            const a = p.view.convertToPdfPoint((q.left - r.left) * k, (q.top - r.top) * k), b = p.view.convertToPdfPoint((q.right - r.left) * k, (q.bottom - r.top) * k);
            rects.push([Math.min(a[0], b[0]), Math.min(a[1], b[1]), Math.max(a[0], b[0]), Math.max(a[1], b[1])]);          // in the PDF's own direction: a page may be turned
          }
        }
        const quads = root.AppMarks.lines(rects);
        if (quads.length) add.push({ page: p.index, kind: "highlight", color: colourOf("highlight"), opacity: num("pdfHighlightOpacity") / 100, quads });
      }
      s.removeAllRanges(); if (add.length) change(add, []);
    }
    list.addEventListener("keydown", e => {
      if (!chosen || way || e.ctrlKey || e.metaKey || e.altKey) return;
      if (e.key === "Escape") { e.stopPropagation(); choose(null); } else if (e.key === "Delete" || e.key === "Backspace") { e.preventDefault(); e.stopPropagation(); change([], [chosen]); }
    });
    list.addEventListener("keydown", e => { if (e.key === "Escape" && tool !== "select") { e.stopPropagation(); setTool("select"); } });
    list.addEventListener("scroll", () => { showPage(); nearby(); }, { passive: true });
    list.addEventListener("wheel", e => { if (e.ctrlKey) { e.preventDefault(); wheel += e.deltaY; if (Math.abs(wheel) > 30) { step(-wheel, { x: e.clientX, y: e.clientY }); wheel = 0; } } }, { passive: false }); let wheel = 0;

    // ---- saving ----
    function soon(ms = num("autosaveDelayMs")) { clearTimeout(timer); if (num("autosaveDelayMs") > 0 && ms > 0 && dirty()) timer = setTimeout(() => (way ? soon(ms) : save()), ms); }          // not while a mark is in the hand: it is in neither place then
    async function save() {
      clearTimeout(timer); if (saving) { await saving; if (!dirty()) return true; }
      if (!dirty() || !canMark()) return !dirty();
      saving = write(); showBar();
      try { return await saving; } finally { saving = null; showBar(); o.changed(); if (!failed) soon(); }
    }
    async function write() {
      const now = top(), entries = [...deletions(), ...[...marks.values()].map(root.AppMarks.toSaved)];
      try {
        let tail = "";
        if (entries.length) {
          tell(entries); const all = await doc.saveDocument();
          if (all.length <= state.keep || first.start.some((b, i) => all[i] !== b)) throw Object.assign(new Error("this PDF is built in a way that marks cannot be added to"), { code: "odd" });
          tail = base64(all.subarray(state.keep));
        }
        const r = await o.api.savePdf(o.path, state.hash, state.keep, tail); state.hash = r.hash; saved = now; failed = ""; if (!says.hidden) explain(); return true;
      } catch (e) {
        failed = e.message || "no answer";
        if (e.code === "conflict") say(o.path + " was changed by another program. Your last marks are only here.", act("Open the New Version", () => { if (root.confirm("Open the new version of " + o.path + "? The marks that are not saved are lost.")) o.reopen(); }));
        else { say("The marks are not saved: " + failed, act("Try Again", save)); if (e.code !== "odd" && !e.status) { const again = num("autosaveRetryMs"); if (again > 0) timer = setTimeout(save, again); } }
        return false;
      }
    }

    // ---- opening ----
    const watch = new ResizeObserver(() => { if (fit) resize(); });
    async function start() {
      try {
        const lib = await load(), bytes = await o.bytes(); if (closed) return;
        const begins = bytes.slice(0, 1024), length = bytes.length;
        const task = lib.getDocument({ data: bytes, useWasm: false, wasmUrl: new URL("vendor/pdfjs/", document.baseURI).href, isEvalSupported: false, enableXfa: false });
        let locked = false; task.onPassword = () => { locked = true; task.destroy(); };
        doc = await task.promise.catch(e => { throw locked ? new Error("it needs a password") : e; }); const page = await doc.getPage(1); if (closed) { doc.destroy(); return; }
        first = page.getViewport({ scale: 1 }); first.start = begins; const s = await o.api.pdfState(o.path).catch(() => null);
        state = s && s.size === length ? { ...s, keep: length } : null;
        for (let i = 0; i < doc.numPages; i++) {
          const p = { index: i, box: el("div", { className: "pdfPage" }), over: svg("svg", { class: "over" }), group: svg("g", {}), text: el("div", { className: "textLayer" }), links: el("div", { className: "pdfLinks" }), found: el("div", { className: "pdfFound" }) };
          p.box.dataset.page = i; p.over.append(p.group); p.box.append(p.over, p.found, p.text, p.links); pages.push(p);
        }
        list.replaceChildren(...pages.map(p => p.box)); wait.hidden = true;
        pageSays.style.minWidth = `calc(${2 * String(pages.length).length}ch + 1.2em + 8px)`;          // as wide as its last page needs: else the bar breaks into two lines on the way there
        resize(); nearby(); watch.observe(list); showPage(); explain(); showBar();
      } catch (e) { if (!closed) { wait.replaceChildren(el("span", {}, o.path + " cannot be shown here: " + (e.message || e)), act("Open It in the Browser's Viewer", () => o.plain())); } }
    }
    showBar(); const ready = start();
    return {
      box, ready, dirty, save, undo, zoom: step, setTool, find, next, askPage, travel, get found() { return { hits, at, says: foundSays.textContent }; }, get tool() { return tool; }, get marks() { return [...marks.values()]; }, get chosen() { return chosen; }, get pages() { return pages; }, get scale() { return scale; }, canUndo: () => done.length > 0,
      shown() { if (doc) { resize(); nearby(); } },
      close() { closed = true; clearTimeout(timer); clearTimeout(resize.t); document.removeEventListener("pointerup", outside); document.removeEventListener("selectionchange", selecting); document.removeEventListener("pointerup", restful); document.removeEventListener("pointercancel", restful); watch.disconnect(); pages.forEach(drop); doc?.destroy(); box.remove(); },
    };
  }
  root.AppPdf = { open, load };
})(typeof window === "undefined" ? globalThis : window);
