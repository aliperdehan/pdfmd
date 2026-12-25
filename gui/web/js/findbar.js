// THE FIND BAR over the text: what is looked for, what stands in its place, and the list of every match. What a match is says find.js; the search runs in a
// worker, so an expression that never ends stops after a time instead of the page. It knows the editor by its contract (editor.js) and the page by `page`:
//   editor()  readable() (a text is shown)  num(setting)  label(command) (its key, for the tooltips)
(function () {
  "use strict";
  const el = (tag, props = {}, ...kids) => { const e = Object.assign(document.createElement(tag), props); e.append(...kids); return e; };
  window.AppFindBar = function (box, page) {
    const field = (name, id) => { const f = el("textarea", { id, rows: 1, spellcheck: false, placeholder: name }); f.setAttribute("aria-label", name); f.autocapitalize = "off"; return f; };
    const sign = (text, name, id) => { const b = el("button", { type: "button", id, textContent: text, title: name, className: "sign" }); b.setAttribute("aria-label", name); b.setAttribute("aria-pressed", "false"); return b; };
    const press = (text, title, id, run) => el("button", { type: "button", id, textContent: text, title, onclick: run });
    const what = field("Find", "findText"), by = field("Replace with", "findBy"), says = el("span", { id: "findSays", className: "dim" });
    says.setAttribute("role", "status");
    const rules = { case: sign("Aa", "Match case", "findCase"), word: sign("W", "Whole words", "findWord"), regex: sign(".*", "Regular expression", "findRegex") };
    const more = press("\u25B8", "Replace", "findMore", () => { showReplace(!replacing); (replacing ? by : what).focus(); });
    const back = press("\u2039", "", "findPrevious", () => go(-1)), on = press("\u203A", "", "findNext", () => go(1));
    const listed = press("List", "List every match", "findList", () => { listing = !listing; listed.setAttribute("aria-pressed", String(listing)); showList(); });
    const one = press("Replace", "Replace this match and go to the next", "findReplace", () => replaceOne()), every = press("Replace All", "Replace every match in this file (one step for Undo)", "findReplaceAll", () => replaceAll());
    const framed = (...kids) => el("div", { className: "frame" }, ...kids), group = (...kids) => el("div", { className: "keys" }, ...kids);
    const second = el("div", { className: "row", hidden: true }, framed(by), group(one, every)), list = el("div", { id: "findRows", hidden: true });
    list.setAttribute("role", "listbox"); list.setAttribute("aria-label", "Matches"); listed.setAttribute("aria-pressed", "false"); more.setAttribute("aria-expanded", "false");
    box.append(el("div", { className: "row" }, more, framed(what, ...Object.values(rules)), group(says, back, on, listed, press("\u2715", "Close (Esc)", "findClose", () => close()))), second, list);
    box.hidden = true; box.setAttribute("role", "search");

    let replacing = false, listing = false, places = [], error = "", busy = false, from = 0, timer = 0, worker = null, home = "", turn = 0, waiting = null;
    const query = () => ({ text: what.value, regex: on_("regex"), case: on_("case"), word: on_("word") }), on_ = r => rules[r].getAttribute("aria-pressed") === "true";
    const count = () => places.length / 2, open_ = () => !box.hidden;

    // One question to the worker; a newer one, or one that takes too long, ends it. A browser that refuses the worker searches in the page.
    function stop() { if (waiting) { clearTimeout(waiting.clock); waiting = null; worker.terminate(); worker = null; } }
    function ask(message) {
      stop();
      const id = ++turn;
      const here = () => {
        const wrong = AppFind.compile(message.q).error;
        return wrong ? { error: wrong } : message.by !== undefined ? { changes: AppFind.changes(message.q, message.by, message.text) } : { places: AppFind.all(message.q, message.text).flatMap(([a, b]) => [a, b]) };
      };
      if (worker === null) { try { worker = new Worker(home = home || URL.createObjectURL(new Blob([AppFind.source], { type: "text/javascript" }))); } catch (e) { worker = undefined; } }
      if (worker === undefined) return Promise.resolve(here());
      return new Promise(done => {
        const seconds = page.num("findSeconds");
        waiting = { clock: seconds > 0 ? setTimeout(() => { stop(); done({ error: "Stopped after " + seconds + " s" }); }, seconds * 1000) : 0 };
        worker.onmessage = e => { if (e.data.id !== id) return; clearTimeout(waiting && waiting.clock); waiting = null; done(e.data); };
        worker.onerror = e => { e.preventDefault(); stop(); worker = undefined; done(here()); };
        worker.postMessage({ id, ...message });
      }).then(answer => (id === turn ? answer : null));
    }

    // Looks again. `move`: on to the first match from where the search began (while the words are typed).
    async function look(move) {
      clearTimeout(timer);
      if (!open_()) return;
      if (!page.readable() || !what.value) { stop(); turn++; places = []; error = ""; busy = false; show(); return; }
      busy = true; show();
      const answer = await ask({ q: query(), text: page.editor().getText() });
      if (!answer) return;                                  // a newer question is on its way
      busy = false; error = answer.error || ""; places = answer.places || [];
      if (move && count()) { const i = first(from); select(i < count() ? i : 0); }
      show();
    }
    // the first match that begins at `at` or later
    function first(at) { let a = 0, b = count(); while (a < b) { const m = (a + b) >> 1; if (places[2 * m] < at) a = m + 1; else b = m; } return a; }
    // the match that is selected now, or -1
    function current() { const s = page.editor().selection(), i = first(s.from); return i < count() && places[2 * i] === s.from && places[2 * i + 1] === s.to ? i : -1; }
    function select(i) { page.editor().setSelection(places[2 * i], places[2 * i + 1], true); }

    function show() {
      const n = count(), at = n ? current() : -1, said = k => k.toLocaleString("en");
      what.setAttribute("aria-invalid", String(!!error));
      if (!busy) { says.textContent = error || (!what.value ? "" : !n ? "Not found" : at >= 0 ? said(at + 1) + " of " + said(n) : said(n) + " found"); says.title = error; }      // while it looks, the last answer stays
      for (const b of [back, on, one, every]) b.disabled = !n;
      page.editor().showFound(open_() ? places : []);
      showList(at);
    }
    function showList(at = -1) {
      list.hidden = !listing || !count();
      if (list.hidden) { list.textContent = ""; list.of = null; return; }
      if (list.of !== places) {
        const text = page.editor().getText(), most = Math.min(count(), page.num("findListMost")), starts = Array.from({ length: most }, (_, i) => places[2 * i]), lines = AppFind.lines(text, starts);
        list.of = places; list.textContent = "";
        list.append(...starts.map((a, i) => {
          const b = places[2 * i + 1], begins = a ? text.lastIndexOf("\n", a - 1) + 1 : 0, left = Math.max(begins, a - 20), end = text.indexOf("\n", a), right = Math.min(end < 0 ? text.length : end, Math.max(a, Math.min(b, a + 80)) + 80);
          const row = el("div", { className: "hit", onclick: () => { select(i); page.editor().focus(); show(); } }, el("span", { className: "no" }, String(lines[i])),
            el("span", { className: "said" }, (left > begins ? "\u2026" : "") + text.slice(left, a), el("mark", {}, text.slice(a, Math.min(b, right))), text.slice(Math.min(b, right), right)));
          row.setAttribute("role", "option"); return row;
        }));
        if (most < count()) list.append(el("div", { className: "dim rest" }, "The first " + most.toLocaleString("en") + " of " + count().toLocaleString("en")));
      }
      [...list.children].forEach((row, i) => { if (row.classList.contains("hit")) row.setAttribute("aria-selected", String(i === at)); });
      if (at >= 0 && list.children[at]) list.children[at].scrollIntoView({ block: "nearest" });
    }

    function go(step) {
      if (!open_()) { open(); if (!what.value) return; }
      if (busy || !count()) { if (what.value) { from = page.editor().selection().from; look(true); } return; }
      const s = page.editor().selection(), at = current(), n = count();
      let i = at >= 0 ? at + step : step > 0 ? first(s.from) : first(s.from) - 1;
      select((i + n) % n); from = page.editor().selection().from; show();      // past the last match on from the first
    }
    async function replaceOne() {
      const at = busy ? -1 : current();
      if (at < 0) { go(1); return; }
      const ed = page.editor(), q = query(), a = places[2 * at], m = AppFind.all(q, ed.getText(), a, places[2 * at + 1], 1)[0];
      if (!m || m[0] !== a) { look(false); return; }
      const insert = AppFind.put(q, by.value, m[2]);
      ed.change([{ from: a, to: m[1], insert }]); from = a + insert.length + (m[1] === a ? 1 : 0);      // an empty match is not found at its own place again
      await look(true);
    }
    async function replaceAll() {
      const ed = page.editor(), text = ed.getText();
      busy = true;
      const answer = await ask({ q: query(), text, by: by.value });
      if (!answer) return;
      busy = false;
      if (answer.error) { error = answer.error; show(); return; }
      if (page.editor() !== ed || ed.getText() !== text) { look(false); return; }                       // typed meanwhile: these places are not true any more
      if (answer.changes.length) ed.change(answer.changes);
      await look(false);
      says.textContent = answer.changes.length.toLocaleString("en") + " replaced";
    }

    function showReplace(yes) { replacing = yes; second.hidden = !yes; more.textContent = yes ? "\u25BE" : "\u25B8"; more.setAttribute("aria-expanded", String(yes)); }
    function grow(f) { f.rows = Math.min(f.value.split("\n").length, 6); }
    // The words of the last search stay in the field; an empty one takes the selection, when that is within a line.
    function open(replace) {
      if (!page.readable()) return;
      const ed = page.editor(), s = ed.selection(), chosen = ed.slice(s.from, s.to);
      back.title = "Previous match (" + page.label("edit.findPrevious") + ")"; on.title = "Next match (" + page.label("edit.findNext") + ")";
      box.hidden = false; from = s.from;
      if (replace) showReplace(true);
      if (!what.value && chosen && !chosen.includes("\n")) what.value = chosen;
      what.focus(); what.select(); look(false);
    }
    function close() { if (!open_()) return; box.hidden = true; stop(); turn++; busy = false; clearTimeout(timer); page.editor().showFound([]); page.editor().focus(); }
    function useSelection() {
      const s = page.editor().selection(), chosen = page.editor().slice(s.from, s.to);
      if (!chosen) return;
      what.value = chosen; grow(what);
      for (const r of ["regex", "word"]) rules[r].setAttribute("aria-pressed", "false");                 // the selected words themselves are meant
      if (open_()) look(false);
    }
    for (const r in rules) rules[r].onclick = () => { rules[r].setAttribute("aria-pressed", String(!on_(r))); look(true); };
    what.addEventListener("input", () => { grow(what); look(true); });
    by.addEventListener("input", () => grow(by));
    box.addEventListener("keydown", e => {
      if (e.isComposing) return;
      if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); close(); return; }
      if (e.key !== "Enter" || !(e.target === what || e.target === by) || e.ctrlKey || e.metaKey) return;
      e.preventDefault();
      if (e.altKey) { e.target.setRangeText("\n", e.target.selectionStart, e.target.selectionEnd, "end"); e.target.dispatchEvent(new Event("input")); }
      else if (e.target === by) replaceOne(); else go(e.shiftKey ? -1 : 1);
    });
    return {
      open, close, go, useSelection, isOpen: open_, busy: () => busy,
      // The text was edited: its matches move with it, and are looked for again after a pause.
      edited() { if (!open_()) return; clearTimeout(timer); timer = setTimeout(() => look(false), page.num("statusDelayMs")); },
      // Another file, or another editor, is shown.
      shown() { if (!open_()) return; places = []; if (!page.readable()) { box.hidden = true; return; } from = page.editor().selection().from; look(false); },
      selected() { if (open_() && !busy && count()) show(); },
    };
  };
})();
