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

  // `place(command)` puts one of the above at the caret; `document()` is the file in front.
  function start({ api, setting, num, ask, toast, document: front, selected, place, added, dialog }) {
    async function attach(kind, file, folder, pattern) {
      const path = front(), r = await api.attach({ document: path, kind, name: file.name, data: await base64(file), folder: setting(folder), pattern: setting(pattern) });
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
      const how = !rows ? "link" : await ask(file.name, rows.length + (rows.length === 1 ? " row, " : " rows, ") + Math.max(...rows.map(r => r.length)) + " columns. A linked file is read again at every build; as text the table stands in the document.", [["link", "Link the File"], ["text", "Put It In as Text"]]);
      if (how === "text") place(filled(rows)); else if (how) { const link = await attach("table", file, "tableFolder", "tableName"); if (link) place(linked(link)); }
    })());
    // As in Word: a field of boxes, by the pointer or the arrow keys. The first row is the head of the table.
    function table() {
      const all = { columns: Math.max(1, Math.floor(num("tableGridColumns")) || 1), rows: Math.max(2, Math.floor(num("tableGridRows")) || 2) }; let columns = Math.min(3, all.columns), rows = Math.min(3, all.rows);
      const node = (tag, more, ...kids) => { const n = Object.assign(document.createElement(tag), more); n.append(...kids); return n; };
      const grid = node("div", { className: "tableGrid", tabIndex: 0 }), says = node("div", { className: "dim", id: "tableSays" }), done = () => { dialog.close(); place(empty(columns, rows)); };
      grid.style.gridTemplateColumns = `repeat(${all.columns}, 1fr)`; grid.setAttribute("role", "group"); grid.setAttribute("aria-label", "Columns and rows, by the arrow keys"); says.setAttribute("aria-live", "polite");
      for (let i = 0; i < all.columns * all.rows; i++) grid.append(node("i", {}));
      const show = () => { [...grid.children].forEach((b, i) => b.classList.toggle("on", i % all.columns < columns && Math.floor(i / all.columns) < rows)); says.textContent = columns + (columns === 1 ? " column, " : " columns, ") + rows + " rows with the head"; };
      const at = e => { const i = [...grid.children].indexOf(e.target); if (i < 0) return false; columns = i % all.columns + 1; rows = Math.max(2, Math.floor(i / all.columns) + 1); show(); return true; };
      grid.addEventListener("pointermove", at); grid.addEventListener("click", e => { if (at(e)) done(); });
      grid.addEventListener("keydown", e => {
        const by = { ArrowRight: [1, 0], ArrowLeft: [-1, 0], ArrowDown: [0, 1], ArrowUp: [0, -1] }[e.key];
        if (by) { columns = Math.min(all.columns, Math.max(1, columns + by[0])); rows = Math.min(all.rows, Math.max(2, rows + by[1])); show(); } else if (e.key === "Enter") done(); else return;
        e.preventDefault();
      });
      dialog.replaceChildren(node("h2", { textContent: "Table" }), grid, says, node("div", { className: "buttons" },
        node("button", { className: "btn first", id: "tableFile", textContent: "From a CSV or Excel File…", onclick: () => { dialog.close(); fromFile(); } }),
        node("button", { className: "btn", textContent: "Cancel", onclick: () => dialog.close() }), node("button", { className: "btn primary", id: "tableGo", textContent: "Insert", onclick: done })));
      show(); dialog.showModal(); grid.focus();
    }
    return { image, table };
  }
  root.AppAttach = { start, picture, linked, empty, filled, rows: rowsOf };
})(typeof window === "undefined" ? globalThis : window);
