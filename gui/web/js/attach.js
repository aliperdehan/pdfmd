// INSERT IMAGE AND TABLE: the file comes from the system's own panel, on every system the one its other programs have. The server says how the text names it (`POST /api/attach`):
// a file that the project has already is linked where it is, another one is copied beside the document. Nothing chosen, nothing changed.
(function (root) {
  "use strict";
  const IMAGES = ".png,.jpg,.jpeg,.gif,.svg,.webp", TABLES = ".csv,.tsv,.xlsx,.xlsm,.xls,.ods";

  // ---- what goes into the text; pure
  // A selected text becomes the caption: one line, its brackets marked when they do not pair up.
  function caption(text) {
    const line = text.trim().replace(/\s+/g, " "); let depth = 0, pairs = true;
    for (const c of line.replace(/\\./g, "")) { if (c === "[") depth++; else if (c === "]" && --depth < 0) pairs = false; }
    return pairs && !depth ? line : line.replace(/\\?([[\]])/g, "\\$1");
  }
  const target = link => (/[\s()<>]/.test(link) ? "<" + link.replace(/[<>]/g, "\\$&") + ">" : link);
  const picture = (link, chosen) => ({ text: "![" + caption(chosen) + "¦](" + target(link) + ")" });
  const linked = link => ({ text: '::: {.csv file="' + link.replace(/["\\]/g, "\\$&") + '"}\n:::¦', block: true });
  const line = cells => "| " + cells.join(" | ") + " |", rule = n => "|" + "---|".repeat(n);
  const empty = (columns, rows) => ({ text: [line(["¦" + " ", ...Array(columns - 1).fill(" ")]), rule(columns), ...Array(rows - 1).fill(line(Array(columns).fill(" ")))].join("\n"), block: true });
  function filled(rows) {
    const columns = Math.max(...rows.map(r => r.length)), cell = c => (c || "").trim().replace(/\s*[\r\n]+\s*/g, " ").replace(/\|/g, "\\|") || " ";
    const [head, ...body] = rows.map(r => line(Array.from({ length: columns }, (_, i) => cell(r[i]))));
    return { text: [head, rule(columns), ...body].join("\n") + "¦", block: true };
  }

  // ---- the panel
  // The browser opens it only straight from a key or a press, so nothing may be waited for before it.
  function choose(accept) {
    return new Promise(done => {
      const input = document.createElement("input"); Object.assign(input, { type: "file", accept, hidden: true, id: "attachFile" }); document.getElementById("attachFile")?.remove(); document.body.append(input);
      input.addEventListener("cancel", () => { input.remove(); done(null); });
      input.addEventListener("change", () => { input.remove(); done(input.files[0] || null); });
      input.click();
    });
  }
  const base64 = file => new Promise((done, fail) => { const r = new FileReader(); r.onload = () => done(r.result.slice(r.result.indexOf(",") + 1)); r.onerror = () => fail(r.error); r.readAsDataURL(file); });

  // The rows of a CSV; what separates its cells is the one of `, ; tab |` that the first line has most of.
  function rowsOf(text) {
    const delim = [",", ";", "\t", "|"].map(d => [d, (text.split("\n")[0] || "").split(d).length]).sort((a, b) => b[1] - a[1])[0][0];
    const rows = []; let row = [], cell = "", q = false;
    for (let i = 0; i < text.length; i++) {
      const c = text[i];
      if (q) { if (c === '"') { if (text[i + 1] === '"') { cell += '"'; i++; } else q = false; } else cell += c; }
      else if (c === '"') q = true;
      else if (c === delim) { row.push(cell); cell = ""; }
      else if (c === "\n" || c === "\r") { if (c === "\r" && text[i + 1] === "\n") i++; row.push(cell); cell = ""; if (!(row.length === 1 && row[0] === "")) rows.push(row); row = []; }
      else cell += c;
    }
    row.push(cell); if (!(row.length === 1 && row[0] === "")) rows.push(row);
    return rows;
  }

  // Said before a table's file from elsewhere is copied; the same words as in the Mac's Attach.swift.
  const copyWarning = (name, copy) => "A copy, " + copy + ", is linked and read again at every build. Later changes to the original will not reach the document: change the copy, or move " + name + " into the project first.";

  // `place(command)` puts one of the above at the caret; `document()` is the file in front.
  function start({ api, setting, num, ask, toast, document: front, selected, place, added, dialog }) {
    const send = async (kind, file, folder, pattern, look) => api.attach({ document: front(), kind, name: file.name, data: await base64(file), folder: setting(folder), pattern: setting(pattern), look });       // look: only what would be done
    async function attach(kind, file, folder, pattern) {
      const path = front(), r = await send(kind, file, folder, pattern, false);
      if (r.copied) { toast(file.name + " was copied to " + r.path, 4000); added(r.path); }
      return front() === path ? r.link : null;                // another tab came to the front meanwhile: its text is not touched
    }
    const said = work => work.catch(e => toast(e.message, 4500));
    const image = () => said((async () => {
      const file = await choose(IMAGES), link = file && await attach("image", file, "pictureFolder", "pictureName"); if (link) place(picture(link, selected()), true);
    })());
    const fromFile = () => said((async () => {
      const file = await choose(TABLES); if (!file) return;
      const text = /\.(csv|tsv)$/i.test(file.name) ? await file.text() : "\uFFFD", rows = text.includes("\uFFFD") ? null : rowsOf(text);        // an Excel file, or one in an older encoding, is read by pdfmd alone
      if (rows && !rows.length) { toast(file.name + " is empty"); return; }
      const wide = rows && Math.max(...rows.map(r => r.length)), size = rows ? rows.length + (rows.length === 1 ? " row, " : " rows, ") + wide + (wide === 1 ? " column. " : " columns. ") : "";
      const offer = (title, text, button) => ask(title, size + text + (rows ? " As text the table stands in the document." : ""), [["link", button], ...(rows ? [["text", "Put It In as Text"]] : [])]);
      // a file from elsewhere is copied, and what is changed in it later never reaches the document
      const seen = await send("table", file, "tableFolder", "tableName", true);
      const how = seen.copied ? await offer(file.name + " is not in this project", copyWarning(file.name, seen.path), "Copy and Link") : rows ? await offer(file.name, "A linked file is read again at every build.", "Link the File") : "link";
      if (how === "text") place(filled(rows)); else if (how) { const link = await attach("table", file, "tableFolder", "tableName"); if (link) place(linked(link)); }
    })());
    // As in Word: a field of boxes, by the pointer or the arrow keys, and two numbers for any size. The boxes are where it starts, no limit: the arrow keys and
    // a drag go on past the edge, and the numbers count on. The first row is the head of the table.
    function table() {
      const all = { columns: Math.max(1, Math.floor(num("tableGridColumns")) || 1), rows: Math.max(2, Math.floor(num("tableGridRows")) || 2) }; let columns = Math.min(3, all.columns), rows = Math.min(3, all.rows);
      const node = (tag, more, ...kids) => { const n = Object.assign(document.createElement(tag), more); n.append(...kids); return n; };
      const grid = node("div", { className: "tableGrid", tabIndex: 0 }), field = (id, min) => node("input", { type: "number", id, min, step: 1 }), wide = field("tableColumns", 1), high = field("tableRows", 2);
      const done = async () => {
        const [c, r] = [columns, rows], most = num("tableAskCells"); dialog.close();
        if (most > 0 && c * r > most && !await ask("A table of " + (c * r).toLocaleString("en") + " cells?", c + " columns and " + r + " rows make the text very long.", [["yes", "Put It In"]])) return;
        try { place(empty(c, r)); } catch (e) { toast("The table was not put in: " + e.message, 4500); }
      };
      grid.style.gridTemplateColumns = `repeat(${all.columns}, 1fr)`; grid.setAttribute("role", "group"); grid.setAttribute("aria-label", "Columns and rows, by the arrow keys");
      for (let i = 0; i < all.columns * all.rows; i++) grid.append(node("i", {}));
      const show = typed => { [...grid.children].forEach((b, i) => b.classList.toggle("on", i % all.columns < columns && Math.floor(i / all.columns) < rows)); if (typed !== wide) wide.value = columns; if (typed !== high) high.value = rows; };
      const take = (c, r, typed) => { columns = Math.max(1, Math.floor(c) || 1); rows = Math.max(2, Math.floor(r) || 2); show(typed); };
      const at = e => { const a = grid.firstChild.getBoundingClientRect(), b = grid.lastChild.getBoundingClientRect(), gap = 1.5; take((e.clientX - a.left + gap) / (b.right - a.left + 2 * gap) * all.columns + 1, (e.clientY - a.top + gap) / (b.bottom - a.top + 2 * gap) * all.rows + 1); };
      grid.addEventListener("pointerdown", e => { try { grid.setPointerCapture(e.pointerId); } catch { /* a press made by a script */ } at(e); });
      grid.addEventListener("pointermove", at); grid.addEventListener("click", e => { at(e); done(); });
      for (const f of [wide, high]) { f.addEventListener("input", () => take(+wide.value, +high.value, f)); f.addEventListener("change", () => show()); f.addEventListener("keydown", e => { if (e.key === "Enter") { e.preventDefault(); done(); } }); }
      grid.addEventListener("keydown", e => {
        const by = { ArrowRight: [1, 0], ArrowLeft: [-1, 0], ArrowDown: [0, 1], ArrowUp: [0, -1] }[e.key];
        if (by) take(columns + by[0], rows + by[1]); else if (e.key === "Enter") done(); else return;
        e.preventDefault();
      });
      dialog.replaceChildren(node("h2", { textContent: "Table" }), grid, node("div", { className: "tableSize" }, node("label", {}, "Columns ", wide), node("label", {}, "Rows ", high), node("span", { className: "dim", textContent: "with the head" })), node("div", { className: "buttons" },
        node("button", { className: "btn first", id: "tableFile", textContent: "From a File…", title: "CSV, TSV, Excel or OpenDocument (.ods)", onclick: () => { dialog.close(); fromFile(); } }),
        node("button", { className: "btn", textContent: "Cancel", onclick: () => dialog.close() }), node("button", { className: "btn primary", id: "tableGo", textContent: "Insert", onclick: done })));
      show(); dialog.showModal(); grid.focus();
    }
    return { image, table };
  }
  root.AppAttach = { start, picture, linked, empty, filled, rows: rowsOf };
})(typeof window === "undefined" ? globalThis : window);
