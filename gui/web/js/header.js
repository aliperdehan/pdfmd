// THE ENGINE IN A DOCUMENT'S HEADER: `pdf-engine: typst` in the YAML between the --- lines at the top, which pdfmd reads on every machine. Read, put in and taken out again
// without touching anything else of the header. pdfmd also takes it inside `pdfmd-options:`, and that one goes first. Pure functions, no page; tests/test_web.py has the cases.
(function (root) {
  "use strict";
  const plain = value => value.replace(/\s+#.*$/, "").trim().replace(/^(["'])(.*)\1$/, "$2");
  const listed = value => plain(value).replace(/^\[(.*)\]$/, "$1").split(",").map(plain).filter(Boolean).join(",");
  const FLOW = /(^|[{,]\s*)(pdf-engine|engine)\s*:\s*("[^"]*"|'[^']*'|\[[^\]]*\]|[^,}]*)/;

  // the lines of the header with their places, and where it ends; null: there is none
  function headerOf(text) {
    if (!/^---[ \t]*\n/.test(text)) return null;
    const lines = []; let at = text.indexOf("\n") + 1;
    while (at < text.length) {
      const next = text.indexOf("\n", at), end = next < 0 ? text.length : next, line = text.slice(at, end);
      if (/^(---|\.\.\.)[ \t]*$/.test(line)) return { lines, close: at, end: next < 0 ? end : end + 1 };
      lines.push({ line, from: at, to: next < 0 ? end : end + 1 }); at = end + 1;
    }
    return null;                                   // never closed: a rule at the top of the text
  }
  const indent = line => /^ */.exec(line)[0].length;
  // the lines that belong to the entry in line i: those further in, and the items of a list
  function extent(lines, i) {
    const own = indent(lines[i].line); let j = i + 1;
    while (j < lines.length && (!lines[j].line.trim() || indent(lines[j].line) > own || indent(lines[j].line) === own && /^ *- /.test(lines[j].line))) j++;
    while (j > i + 1 && !lines[j - 1].line.trim()) j--;
    return j;
  }
  // every place that names an engine, the one that counts first: {value, from, to (of the value), gone: {from, to}}
  function entries(text) {
    const head = headerOf(text), nested = [], top = []; if (!head) return [];
    const { lines } = head;
    const entry = (i, m) => {
      const end = extent(lines, i), start = lines[i].from + m[1].length, item = lines.slice(i + 1, end).map(l => (/^\s*- (.*)$/.exec(l.line) || [])[1]).filter(Boolean);
      return { value: m[2].trim() ? listed(m[2]) : item.map(plain).join(","), from: start, to: lines[end - 1].from + lines[end - 1].line.length, gone: { from: lines[i].from, to: lines[end - 1].to } };
    };
    for (let i = 0; i < lines.length; i++) {
      const own = /^(pdf-engine\s*:)(.*)$/.exec(lines[i].line), options = /^pdfmd-options\s*:\s*(.*)$/.exec(lines[i].line);
      if (own) top.push(entry(i, own));
      if (!options) continue;
      const end = extent(lines, i), flow = options[1].startsWith("{") && FLOW.exec(options[1]);
      if (flow) {
        const at = lines[i].from + lines[i].line.length - options[1].length, from = at + flow.index + flow[0].length - flow[3].length, inside = options[1].slice(1, options[1].lastIndexOf("}"));
        const after = options[1].slice(flow.index + flow[0].length), first = flow[1].startsWith("{"), alone = !inside.replace(FLOW, "").replace(/[\s,]/g, "");
        const more = /^\s*,\s*/.exec(after);
        nested.push({ value: listed(flow[3]), from, to: from + flow[3].trimEnd().length, gone: alone ? { from: lines[i].from, to: lines[i].to } : first ? { from: at + 1, to: at + flow.index + flow[0].length + (more ? more[0].length : 0) } : { from: at + flow.index, to: at + flow.index + flow[0].trimEnd().length } });
      }
      const inner = Math.min(...lines.slice(i + 1, end).filter(l => l.line.trim()).map(l => indent(l.line)));
      for (let j = i + 1; j < end; j++) {
        const m = /^( +(?:pdf-engine|engine)\s*:)(.*)$/.exec(lines[j].line); if (!m || indent(lines[j].line) !== inner) continue;
        const e = entry(j, m); if (j === i + 1 && extent(lines, j) === end) e.gone.from = lines[i].from;         // the only option: its heading goes too
        nested.push(e);
      }
    }
    return [...nested, ...top];
  }

  const engine = text => entries(text)[0]?.value || "";
  // What puts the engine in ("" takes it away): changes in the order of the text, for the editor's `change`. None: it is so already.
  function change(text, name) {
    const found = entries(text), head = headerOf(text);
    if (!name) {
      const gone = found.map(e => e.gone).sort((a, b) => a.from - b.from), left = head ? head.lines.filter(l => l.line.trim() && !gone.some(g => l.from >= g.from && l.from < g.to && g.to >= l.to)) : [];
      if (gone.length && !left.length) return [{ from: 0, to: head.end + /^\n*/.exec(text.slice(head.end))[0].length, insert: "" }];
      return gone.map(g => ({ ...g, insert: "" }));
    }
    if (found.length) return found[0].value === name ? [] : [{ from: found[0].from, to: found[0].to, insert: (text[found[0].from - 1] === ":" ? " " : "") + name }];
    return [head ? { from: head.close, to: head.close, insert: "pdf-engine: " + name + "\n" } : { from: 0, to: 0, insert: "---\npdf-engine: " + name + "\n---\n\n" }];
  }
  root.AppHeader = { engine, change };
})(typeof window === "undefined" ? globalThis : window);
