// The only file that knows where data comes from. Two sources, chosen once: the core when the page is served by `pdfmd --serve` (the
// endpoints named in the comments below, JSON, `api: 1`), else fixtures/fixtures.js and a stand-in renderer (a file opened from disk, the Mac
// app's window today, and every `#selftest`). The UI above does not change. Every function returns a Promise.
(function () {
  "use strict";
  const F = window.FIXTURES;
  const later = (v, ms = 0) => new Promise(r => setTimeout(() => r(structuredClone(v)), ms));
  // What a window keeps for the page (`window.__colophonKept`, the Mac's: its browser store starts empty with every window, as the address does): the settings, the
  // layout, the side panel. The window is told of each change; the rest stays in the browser's store.
  const kept = window.__colophonKept, isKept = k => !!kept && /^(set\.[A-Za-z.]+|layout|side|convertStars|convertCounts)$/.test(k);
  const store = {
    get: (k, d) => { if (isKept(k)) return k in kept ? kept[k] : d; try { const v = localStorage.getItem("app." + k); return v == null ? d : JSON.parse(v); } catch { return d; } },
    set: (k, v) => { if (isKept(k)) { if (v === undefined) delete kept[k]; else kept[k] = v; window.NATIVE?.post({ type: "keep", key: k, value: v === undefined ? null : JSON.stringify(v) }); return; }
      try { if (v === undefined) localStorage.removeItem("app." + k); else localStorage.setItem("app." + k, JSON.stringify(v)); } catch { /* private mode */ } },
  };

  // ---- the stand-in for the core's live render --------------------------------------------------------------------------------
  // The real one is pandoc (CommonMark with source positions) behind POST /render; this one knows headings, paragraphs, lists, tables, fences and
  // the inline marks, and it CLOSES an unfinished **bold / *italic / `code` for display (shown dimmed until the author really closes it).
  const esc = s => s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
  function inline(s) {
    const codes = [];
    s = esc(s).replace(/`([^`]+)`/g, (_, c) => "\u0000" + (codes.push("<code>" + c + "</code>") - 1) + "\u0000");
    s = s.replace(/`([^`]*)$/, (_, c) => "\u0000" + (codes.push('<code class="pending">' + c + "</code>") - 1) + "\u0000");   // an unfinished `code
    s = s.replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>").replace(/\*\*(\S.*)$/, '<strong class="pending">$1</strong>');
    s = s.replace(/\*(\S(?:.*?\S)?)\*/g, "<em>$1</em>").replace(/\*(\S.*)$/, '<em class="pending">$1</em>');
    s = s.replace(/&lt;!--([\s\S]*?)--&gt;/g, '<span class="cmt" title="a comment: it is not in the output">&lt;!--$1--&gt;</span>').replace(/&lt;!--([\s\S]*)$/, '<span class="cmt pending" title="an unfinished comment, closed for display">&lt;!--$1--&gt;</span>');   // an unfinished <!-- would hide the rest of the page in a real render
    s = s.replace(/\[([^\]]+)\]\(([^)\s]+)\)/g, '<a href="$2">$1</a>').replace(/\$\$?([^$]+)\$\$?/g, '<span class="pending" title="math: the core renders it">$&</span>').replace(/\$([^$]+)$/, '<span class="pending" title="unfinished math, closed for display">$$$1$$</span>');
    return s.replace(/\u0000(\d+)\u0000/g, (_, i) => codes[+i]);
  }
  // `cache` maps the source text of a block to pandoc's HTML of it: a block that did not change is taken from there (its line numbers shifted),
  // one that did is made by this stand-in. The core will do the same with a hash of the block: a render costs what changed.
  function standIn(name, text, cache, stats) {
    const lines = text.split("\n");
    let i = 0, out = "";
    if (lines[0] === "---") { i = lines.indexOf("---", 1) + 1 || 0; }   // the YAML block is not shown
    const posOf = (a, b) => ` data-pos="${name}@${a + 1}:1-${b + 1}:1"`;
    const key = (a, b) => lines.slice(a, b).join("\n").replace(/\s+$/, "");
    function block(a, b, make) {                                          // lines a..b-1 (0-based) are one block
      const hit = cache && cache.get(key(a, b));
      if (hit) { if (stats) stats.kept++; const d = a + 1 - hit.a; return hit.html.replace(/@(\d+):(\d+)-(\d+):(\d+)/g, (_, p, q, r, t) => `@${+p + d}:${q}-${+r + d}:${t}`); }
      if (stats) stats.rendered++;
      return make(posOf(a, b));
    }
    while (i < lines.length) {
      const L = lines[i];
      if (!L.trim()) { i++; continue; }
      let m; const start = i;
      if ((m = /^(#{1,6})\s+(.*)/.exec(L))) { i++; out += block(start, i, p => `<h${m[1].length}${p}>${inline(m[2])}</h${m[1].length}>\n`); continue; }
      if (/^```/.test(L)) { let j = i + 1; while (j < lines.length && !/^```/.test(lines[j])) j++; i = j + 1; out += block(start, i, p => `<pre${p}><code>${esc(lines.slice(start + 1, j).join("\n"))}</code></pre>\n`); continue; }
      if (/^\s*([-*]|\d+\.)\s/.test(L)) { const tag = /^\s*\d+\./.test(L) ? "ol" : "ul"; while (i < lines.length && /^\s*([-*]|\d+\.)\s/.test(lines[i])) i++;
        out += block(start, i, p => `<${tag}${p}>${lines.slice(start, i).map(l => `<li>${inline(l.replace(/^\s*([-*]|\d+\.)\s+(\[[ x]\]\s+)?/, ""))}</li>`).join("")}</${tag}>\n`); continue; }
      if (/^\|/.test(L)) { while (i < lines.length && /^\|/.test(lines[i])) i++; const rows = lines.slice(start, i), cells = r => r.replace(/^\||\|$/g, "").split("|").map(c => c.trim());
        out += block(start, i, p => `<table${p}><thead><tr>${cells(rows[0]).map(c => `<th>${inline(c)}</th>`).join("")}</tr></thead><tbody>${rows.slice(2).map(r => `<tr>${cells(r).map(c => `<td>${inline(c)}</td>`).join("")}</tr>`).join("")}</tbody></table>\n`); continue; }
      if (/^>/.test(L)) { while (i < lines.length && /^>/.test(lines[i])) i++; out += block(start, i, p => `<blockquote${p}>${inline(lines.slice(start, i).map(l => l.replace(/^>\s?/, "")).join(" "))}</blockquote>\n`); continue; }
      while (i < lines.length && lines[i].trim() && !/^(#|```|\||>|\s*([-*]|\d+\.)\s)/.test(lines[i])) i++;
      if (i === start) i++;
      out += block(start, i, p => `<p${p}>${inline(lines.slice(start, i).join(" "))}</p>\n`);
    }
    return out;
  }

  // the cache of a file: the source text of each block of its first text -> pandoc's HTML of that block
  const CACHE = {};
  function partial(p, text, unchanged) {
    if (!CACHE[p] && F.preview[p]) {
      const lines = F.files[p].text.split("\n"), tpl = document.createElement("template"); tpl.innerHTML = F.preview[p];
      const nodes = [...tpl.content.children].map(n => { const m = /@(\d+):\d+-(\d+):(\d+)/.exec(n.getAttribute("data-pos") || ""); return { n, a: m ? +m[1] : 0, c: m ? (+m[3] === 1 && +m[2] > +m[1] ? +m[2] - 1 : +m[2]) : 0 }; });
      nodes.forEach((x, i) => { const nx = nodes[i + 1]; if (nx && nx.a) x.c = Math.min(x.c, nx.a - 1); });
      CACHE[p] = new Map();
      for (const x of nodes) if (x.a) CACHE[p].set(lines.slice(x.a - 1, x.c).join("\n").replace(/\s+$/, ""), { a: x.a, html: x.n.outerHTML + "\n" });
    }
    if (unchanged && F.preview[p]) return { html: F.preview[p], stats: { kept: 0, rendered: 0 } };
    const stats = { kept: 0, rendered: 0 };
    return { html: standIn(p, text, CACHE[p], stats), stats };
  }

  // ---- settings: a schema-driven validator (type, choices; no per-key code) ----------------------------------------------------
  // rows that only the web UI has (the real ones come from the same schema file as the others, S2): the live view's own numbers are
  // settings, not constants
  const EXTRA = [
    { key: "editorKind", kind: "choice", choices: ["codemirror", "plain"], default: "codemirror", tab: "Editor", help: "which editor the page uses: the vendored CodeMirror 6, or a plain text box (the Mac app can use its native editor)" },
    { key: "fontSize", kind: "number", default: "13.5", tab: "Editor", help: "the size of the text in the editor, in pixels" },
    { key: "fontSizeStep", kind: "number", default: "1", tab: "Editor", help: "each Zoom In or Zoom Out changes the size of the text in the editor by this many pixels, until the page is closed" },
    { key: "tabWidth", kind: "number", default: "4", tab: "Editor", help: "how wide a tab is, in characters (1 to 1000): for Tab, Shift Right and Shift Left, and for the tab characters in the text" },
    { key: "tabSpaces", kind: "flag", default: "1", tab: "Editor", help: "1 = Tab and Shift Right put in spaces up to the next tab stop, 0 = a tab character (which YAML front matter does not allow). Esc and then Tab goes on to the next control" },
    { key: "textInset", kind: "number", default: "6", tab: "Editor", help: "space left and right of the text in the editor, in pixels" },
    { key: "lineNumberSeparator", kind: "flag", default: "0", tab: "Editor", help: "1 = a thin line between the line numbers and the text" },
    { key: "markBrackets", kind: "flag", default: "1", tab: "Editor", help: "1 = with the caret beside a bracket, ( [ or {, it and its partner are marked" },
    { key: "markSameWords", kind: "flag", default: "1", tab: "Editor", help: "1 = with a word selected, the other places on the screen where it stands are marked" },
    { key: "pairMarkOpacity", kind: "number", default: "18", tab: "Editor", help: "how strongly matching brackets and the same words are marked, in per cent of the text's colour" },
    { key: "bracketScanChars", kind: "number", default: "100000", tab: "Editor", help: "a matching bracket farther away than this many characters is not looked for; 0 = in the whole text" },
    { key: "wrapIndent", kind: "number", default: "50", tab: "Editor", help: "a long line that is wrapped goes on as far in as it starts, by at most this share of the width, in per cent; 0 = at the left edge" },
    { key: "symbolInsert", kind: "choice", choices: ["ascii", "unicode"], default: "ascii", tab: "Editor", help: "the symbols picker (Greek letters, math) inserts the LaTeX equivalent ($\\alpha$, plain ASCII, preferred) or the Unicode character itself" },
    { key: "inlineMarks", kind: "choice", choices: ["whole", "cursor"], default: "whole", tab: "Live view", help: "which Markdown marks appear in the paragraph being edited in Inline Editing" },
    { key: "renderAutoMaxLines", kind: "number", default: "3000", tab: "Live view", help: "render mode auto: a file of up to this many lines renders after every edit (instant); a longer one renders on save (watch)" },
    { key: "renderDelayMs", kind: "number", default: "150", tab: "Live view", help: "instant mode: how long the page waits after the last keystroke before it renders" },
    { key: "statusSliceChars", kind: "number", default: "1000000", tab: "Editor", help: "the words and characters of a text (or of a selection) up to this many characters are counted at every key, those of a longer one after a pause and in steps of this size (0 = always all at once)" },
    { key: "encodings", kind: "text", default: "utf-16, utf-16le, windows-1251, windows-1252, iso-8859-1, koi8-r, cp866, x-mac-cyrillic, macintosh, windows-1250, windows-1254, shift_jis, gb18030, euc-kr", tab: "Editor", help: "the encodings a file that is not UTF-8 can be read in: IANA names, separated by commas" },
    { key: "statusDelayMs", kind: "number", default: "250", tab: "Editor", help: "how long the count of a long text waits after the last keystroke" },
    { key: "findSeconds", kind: "number", default: "5", tab: "Editor", help: "a search in the text that has not ended after this many seconds is stopped (a regular expression can run for ever); 0 = it is never stopped" },
    { key: "findListMost", kind: "number", default: "1000", tab: "Editor", help: "the find bar's List shows at most this many matches; all of them are counted and replaced" },
    { key: "autosaveDelayMs", kind: "number", default: "1000", tab: "Editor", help: "a changed file is saved after a pause of this many milliseconds in the typing (0 = only when you save); not while lines wait for your choice that another program changed too" },
    { key: "autosaveRetryMs", kind: "number", default: "5000", tab: "Editor", help: "a file that could not be saved by itself (no answer, a full disk) is tried again after this many milliseconds (0 = at the next change)" },
    { key: "downloadLookMs", kind: "number", default: "500", tab: "Editor", help: "how often the window with the programs asks how far a download is, in milliseconds" },
    { key: "wordAutoPage", kind: "flag", default: "0", tab: "Live view", help: "show the Word page automatically after a pause outside archives" },
    { key: "wordCacheMiB", kind: "number", default: "128", tab: "Live view", help: "space for private Word previews in MiB (zero keeps none)" },
    { key: "serverAnswerMs", kind: "number", default: "5000", tab: "Editor", help: "when pdfmd's server has not answered a save, or a look at a file, for this many milliseconds, the page says so and tries again (0 = it waits as long as it takes)" },
    { key: "outsideMarks", kind: "flag", default: "1", tab: "Editor", help: "1 = the lines that another program changed in an open file have a bar at their edge; a click on it shows what stood there, with Put Back and Keep (0 = they are taken without a sign; lines that you changed too are always shown in both versions)" },
    { key: "outsideWholeFilePercent", kind: "number", default: "60", tab: "Editor", help: "when another program changed more than this share of the lines, no line is marked: a notice says so and offers the comparison (100 = the lines are always marked)" },
    { key: "outsideMarkOpacity", kind: "number", default: "10", tab: "Editor", help: "how strongly the lines that another program changed are tinted, in per cent (0 = only the bar at their edge)" },
    { key: "outsideCardLines", kind: "number", default: "12", tab: "Editor", help: "the other version of changed lines is shown in at most this many rows; a longer one scrolls in its card" },
    { key: "diskCheckMs", kind: "number", default: "2000", tab: "Editor", help: "milliseconds between checks for outside edits (0 = only check when the page gains focus)" },
    { key: "focusHint", kind: "flag", default: "1", tab: "Editor", help: "1 = entering focus mode shows a short notice that Esc leaves it (0 = no notice)" },
    { key: "focusLeaveButton", kind: "flag", default: "0", tab: "Editor", help: "1 = focus mode shows a small Leave button in the bottom-right corner (0 = nothing is drawn over the text; Esc leaves)" },
    { key: "pictureFolder", kind: "text", default: "images", tab: "Editor", help: "the folder beside the document that a picture from elsewhere is copied into" },
    { key: "pictureName", kind: "text", default: "{document}-{number}", tab: "Editor", help: "the name of a copy: {document}, {name} and {number}. Paste also accepts {time} and uses picture for {name}" },
    { key: "tableFolder", kind: "text", default: "tables", tab: "Editor", help: "the folder beside the document that a table's file from elsewhere is copied into" },
    { key: "tableName", kind: "text", default: "{name}", tab: "Editor", help: "the name of such a copy: {document}, {name} (the file's own) and {number}" },
    { key: "tableGridColumns", kind: "number", default: "10", tab: "Editor", help: "how many boxes Insert Table shows side by side; the table can have more" },
    { key: "tableGridRows", kind: "number", default: "8", tab: "Editor", help: "how many boxes Insert Table shows below each other, with the head; the table can have more" },
    { key: "tableAskCells", kind: "number", default: "10000", tab: "Editor", help: "Insert Table asks before it puts in more cells than this (0 = never)" },
    { key: "fileIcons", kind: "choice", choices: ["colour", "plain", "page", "simple"], default: "colour", tab: "Editor", help: "the icons of the file list: colour = a mark for each type of file, in the colour of its group (color.fileText and so on); plain = the same marks in grey; page = the mark on a small sheet; simple = a sheet for most files" },
    { key: "convertLayout", kind: "choice", choices: ["names", "cards"], default: "names", tab: "Editor", help: "show the formats in Convert as names or cards" },
    { key: "pdfCropPixels", kind: "number", default: "1024", tab: "PDF", help: "long edge in pixels for detecting white margins, up to the page size at 72 dpi" },
    { key: "pdfFoldAfter", kind: "number", default: "12", tab: "PDF", help: "fold longer PDF trays after this many pages (0 shows all pages)" },
    { key: "convertMost", kind: "number", default: "2", tab: "Editor", help: "how many frequently used formats follow the stars in Convert (0 hides them)" },
    { key: "tabNameMin", kind: "number", default: "10", tab: "Editor", help: "when the tabs do not fit, the long names of those behind are cut, down to about this many characters, before the row is scrolled (0 = names are never cut); the tab in front keeps its whole name" },
    { key: "tellUpdates", kind: "flag", default: "1", tab: "Editor", help: "1 = the status bar says when GitHub has a page for a newer version, with a link to it; after an answer it is not asked again for a day, nothing is installed (0 = never asked)" },
    { key: "reopenTabs", kind: "flag", default: "1", tab: "Editor", help: "1 = a folder opens with the tabs it had the last time (0 = with its main document)" },
    { key: "mainDocument", kind: "choice", choices: ["keep", "newest"], default: "keep", tab: "Editor", help: "the main document of a folder (Build with Shift makes it) when none is pinned: keep = the one the folder was opened with stays; newest = pdfmd chooses again each time, and of equals it takes the one that was saved last" },
    { key: "pdfHighlightColors", kind: "text", default: "#ffd60a, #7ee08a, #7cc4ff, #ff9ccb", tab: "PDF", help: "the highlighter's colours, as #rrggbb with commas between them; the last one used is kept" },
    { key: "pdfPenColors", kind: "text", default: "#1d1d1f, #d92d20, #1668dc, #1b8a3a", tab: "PDF", help: "the pen's colours, written the same way" },
    { key: "pdfHighlightWidth", kind: "number", default: "14", tab: "PDF", help: "how broad the highlighter paints where there is no text, in points" },
    { key: "pdfHighlightOpacity", kind: "number", default: "45", tab: "PDF", help: "how strong the highlighter's colour is, in per cent" },
    { key: "pdfPenWidth", kind: "number", default: "1.8", tab: "PDF", help: "how broad the pen's line is, in points" },
    { key: "pdfEraserSize", kind: "number", default: "16", tab: "PDF", help: "how broad the eraser is, in points of the page; it takes every mark it touches" },
    { key: "renderMode", kind: "choice", choices: ["auto", "instant", "watch", "manual"], default: "auto", tab: "Live view", help: "when the live view follows the text: instant = after every pause in the typing, watch = when the file is saved, manual = on Reload, auto = instant for files up to renderAutoMaxLines lines, else watch" },
    { key: "scrollTogether", kind: "flag", default: "1", tab: "Live view", help: "1 = the text and the live view scroll together, whichever of them is moved (0 = each by itself)" },
    { key: "mirrorSource", kind: "flag", default: "1", tab: "Live view", help: "1 = a selection in the source marks the part of the preview that it makes, and a block under the pointer marks its source lines" },
    { key: "mirrorRestMs", kind: "number", default: "150", tab: "Live view", help: "nothing is marked while the live view scrolls, nor until it has rested this many milliseconds" },
  ];
  // the colours follow the syntax table, so that a role added there has its row; the themes are what the page carries
  const shared = F.settingsSchema.filter(s => !EXTRA.some(e => e.key === s.key) && !/^(color|category)\./.test(s.key)).map(s => (/^theme(Dark)?$/.test(s.key) ? { ...s, kind: "choice", choices: Object.keys(F.themes) } : s));
  const groups = ["attributes", "characters", "commands", "comments", "keywords", "numbers", "strings", "types", "values", "variables", "text"], colour = (key, what) => ({ key: "color." + key, kind: "text", default: "", tab: "Colours", help: `colour of ${what}: #RRGGBB or #LIGHT,#DARK (empty = the theme's)` });
  const schema = [...EXTRA, ...shared, ...F.syntaxes.roles.flatMap(r => [colour(r.key, r.help || r.key), { key: "category." + r.key, kind: "choice", choices: groups, default: r.category, tab: "Colours", help: `the theme category that colours ${r.help || r.key} (text = no colouring)` }]), colour("lineNumbers", "the line numbers"),
    ...Object.entries({ fileText: "texts", fileData: "data and pictures", fileStyle: "settings and styles", fileResult: "results" }).map(([key, what]) => ({ ...colour(key, ""), help: `colour of the icons of ${what} in the file list: #RRGGBB or #LIGHT,#DARK (empty = the usual one)` }))];
  // The other rows are the Mac app's: the page obeys its own and those of the colours, and shows no switch that does nothing.
  const OURS = k => EXTRA.some(e => e.key === k) || /^(theme|color\.|category\.)/.test(k);
  const bySchema = Object.fromEntries(schema.map(s => [s.key, s]));
  function validate(key, raw) {
    const s = bySchema[key]; if (!s) return { error: "no such setting" };
    const t = String(raw).trim();
    if (s.kind === "flag") { const v = { "1": 1, on: 1, yes: 1, true: 1, "0": 0, off: 0, no: 0, false: 0 }[t.toLowerCase()]; return v == null ? { error: "use on or off" } : { value: String(v) }; }
    if (key === "wordCacheMiB" && (!Number.isInteger(+t) || +t < 0 || +t > 4096)) return { error: "Choose 0 to 4096 MiB." };
    if (s.kind === "number") return t !== "" && isFinite(+t) ? { value: String(+t) } : { error: "a number, please" };
    if (s.kind === "choice") { const hit = (s.choices || []).find(c => c.toLowerCase() === t.toLowerCase()); return hit ? { value: hit } : { error: "one of: " + (s.choices || []).join(", ") }; }
    return { value: t };
  }

  // ---- the core: `pdfmd --serve` --------------------------------------------------------------------------------------------------
  // Decided once: a page served over http that finds the core's /api/project is live; a selftest never is (it is written for the demo).
  const probe = (async () => {
    if (!/^https?:$/.test(location.protocol) || location.hash.startsWith("#selftest")) return false;
    if (location.search && new URLSearchParams(location.search).get("reader") === "1") return true;
    try { const r = await fetch("/api/project", { credentials: "same-origin" }); return r.ok && (await r.json()).api === 1; } catch { return false; }
  })();
  // `limit`: after so many milliseconds without an answer it fails as if there were no server (0 = it waits). Whether a write arrived is not known then.
  async function call(method, url, body, limit = 0) {
    const stop = limit > 0 ? new AbortController() : null, timer = stop && setTimeout(() => stop.abort(), limit);
    try {
      const r = await fetch(url, { method, credentials: "same-origin", headers: body ? { "Content-Type": "application/json" } : {}, body: body ? JSON.stringify(body) : undefined, signal: stop ? stop.signal : undefined });
      const j = await r.json().catch(e => { if (stop && stop.signal.aborted) throw e; return { error: r.statusText || "no answer", code: "bad_answer" }; });
      if (!r.ok) { const e = new Error(j.error || r.statusText); e.status = r.status; e.code = j.code; e.answer = j; throw e; }
      if (j.keeps && j.keeps.warning) window.dispatchEvent(new CustomEvent("colophon-keeps", { detail: j.keeps.warning }));        // few automatic versions are left, or the versions went to git for the first time (a save, a build)
      return j;
    } finally { if (timer) clearTimeout(timer); }
  }
  // Looking at a file and saving it are done in no time; opening one is not limited (a cloud folder may have to fetch it first).
  const quick = () => +store.get("set.serverAnswerMs", bySchema.serverAnswerMs.default) || 0;
  // The version each file had when it was read: {mtime, hash}. A save sends it back, and the core answers 409 when the content on disk is
  // another one (an older core knows only the time).
  // Beside it how the file is written (BOM, line endings), which only reading it tells: one that is gone and is written again gets the same.
  const versions = {}, versionOf = (r, was = {}) => ({ mtime: r.mtime, hash: r.hash, encoding: r.encoding || was.encoding, lineEnding: r.lineEnding || was.lineEnding, mixedLineEndings: r.mixedLineEndings ?? was.mixedLineEndings });
  const wanted = {};          // the line ending and the encoding a person has chosen for a file, until a save has written them: {convertLineEnding, convertEncoding}
  let job = null;             // a promise of the id of the build that runs: Stop may be pressed before the core has answered
  // A build of the core: its lines come as server-sent events, its answer is the last one. The browser reconnects a broken stream by itself
  // (with the number of the last event); when the server is gone, the build is over for the page.
  const follow = (id, onLine) => new Promise(resolve => {
    const stream = new EventSource(`/api/job/${id}/events`), end = r => { stream.close(); resolve(r); };
    stream.addEventListener("line", e => onLine(JSON.parse(e.data)));
    stream.addEventListener("end", e => end(JSON.parse(e.data)));
    stream.onerror = () => call("GET", "/api/job/" + id).catch(() => end({ ok: false, error: { message: "The server stopped answering." } }));
  });
  const lastHtml = {};
  const live = {
    project: () => call("GET", "/api/project" + (store.get("set.mainDocument", "keep") === "newest" ? "?main=newest" : "")),
    chooseMain: name => call("PUT", "/api/project", {main: name}),
    readFile: async p => { const r = await call("GET", "/api/file?path=" + encodeURIComponent(p)); versions[p] = versionOf(r); return r; },
    peekFile: p => call("GET", "/api/file?path=" + encodeURIComponent(p), undefined, quick()),      // the same, without taking its version for the next save: a look at what the disk has
    deleteFile: (path, sure) => call("DELETE", "/api/file", { path, sure }), putFileBack: id => call("POST", "/api/file/back", { id }),        // 409 `sure`: it is not empty, `answer.hash` is what to ask about
    update: () => call("GET", "/api/update"),                          // {version, page} of a newer version, or nothing
    // `again`: a file that was open and is gone, not a new one
    createFile: async (name, text = "", again = false) => {
      const { encoding, lineEnding } = (again && versions[name]) || {}, r = await call("POST", "/api/file", { path: name, text, encoding, lineEnding }, quick());
      versions[name] = versionOf(r, { encoding, lineEnding }); return r;
    },
    writeFile: async (p, text) => {
      const chosen = wanted[p], r = await call("PUT", "/api/file", { path: p, text, ...versions[p], ...chosen }, quick());
      versions[p] = versionOf(r, versions[p]); if (wanted[p] === chosen) delete wanted[p]; return r;
    },
    commands: async () => { try { const r = await fetch("commands.json"); return r.ok ? await r.json() : F.commands; } catch { return F.commands; } },      // the menus and keys of every Colophon window
    fileIcons: async () => { try { const r = await fetch("fileicons.json"); return r.ok ? await r.json() : F.fileIcons; } catch { return F.fileIcons; } },      // the icons of the file list, the Mac's too
    lastTabs: () => call("GET", "/api/tabs"),                           // {open: [files], front}: what was open in this folder
    keepTabs: (open, front) => call("PUT", "/api/tabs", { open, front }),
    // An opened .mdz (project().mdz, or null): {file, place, protected, why, code: {state, files}, changed, outside, recovered, links}
    mdz: () => call("GET", "/api/mdz", undefined, quick()),
    linkMdz: (from, to) => call("GET", "/api/link?" + new URLSearchParams({ from, to })),       // where a link of the text `from` leads in the archive: {path, place}, or {path: null, why, target?, allowed?}
    openLinkMdz: (from, to, target) => call("POST", "/api/link", { from, to, target }),        // opens an outside link after Open Anyway: {kind, name, target, place, text?, id?, readOnly: true}
    allowMdz: what => call("PUT", "/api/mdz", what),                    // {editing: true}, or {code: "once" | "always", shown: code.shown}: two questions, never one. 409 `code_changed`: the code is not the one that was shown
    saveMdz: (links, main) => call("POST", "/api/mdz", { ...(links && { links }), ...(main && { main }) }), // {saved, conflict}: not limited in time, a big project takes a while. 409 `links`: what to do with its symbolic links; `first`: which of `candidates` opens first
    closeMdz: discard => call("DELETE", "/api/mdz", { discard: !!discard }),      // 409 `changed`: text that is not in it
    // A copy for other people: {file, with: [names], without: [names]} gives the rows of pdfmd's --share-list; the same with `keep` makes the copy, as a job like a build
    sharePlan: choice => call("POST", "/api/share/plan", choice),
    share: async choice => {                                            // {ok, name, size, check: {ok, skipped, says}, code, not_kept, error, stopped}; a `name` without `ok`: it was made, but it did not build by itself
      try { job = call("POST", "/api/share", choice).then(a => a.job); return await follow(await job, () => {}); } catch (e) { return { ok: false, error: { message: e.message } }; } finally { job = null; }
    },
    sharedUrl: async () => "/api/share",                                // the copy that was made last
    // a picture from the web, fetched by pdfmd, as an address for <img> (an SVG as data: opened by itself, it is then no page of this server)
    webPicture: async url => {
      const r = await fetch("/api/picture", { method: "POST", credentials: "same-origin", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ url }) });
      if (!r.ok) throw new Error((await r.json().catch(() => ({}))).error || r.statusText);
      const picture = await r.blob(); if (picture.type !== "image/svg+xml") return URL.createObjectURL(picture);
      return new Promise((done, no) => { const f = new FileReader(); f.onload = () => done(f.result); f.onerror = () => no(f.error); f.readAsDataURL(picture); });
    },
    dropUnsaved: () => call("DELETE", "/api/unsaved"),                  // a text without a place yet: its folder goes, when it was saved elsewhere or nobody wants it
    hints: async () => (await call("GET", "/api/hints")).seen,
    seeHint: id => call("PUT", "/api/hints", { seen: id }),             // null: none was read
    pdfState: p => call("GET", "/api/pdf?path=" + encodeURIComponent(p)),               // {size, hash, madeFrom}: madeFrom, the document whose build replaces it
    savePdf: (p, hash, keep, tail, textBoxes, exportOnly, printOptions) => call("PUT", "/api/pdf", { path: p, hash, keep, tail, textBoxes, exportOnly, printOptions }),        // the first `keep` bytes stay, `tail` (base64) follows them
    copyPdf: p => call("POST", "/api/pdf", { path: p }),                // a copy that no build replaces
    attach: r => call("POST", "/api/attach", r),                                                          // {path, link, home, copied}: a file that a person chose for a text
    built: p => call("GET", "/api/built?path=" + encodeURIComponent(p)),                                  // {pdf, made, older}: the PDF beside a document
    document: async p => (await call("GET", "/api/document?path=" + encodeURIComponent(p))).document,      // the document a part belongs to, or null
    outline: async p => (await call("GET", "/api/outline?path=" + encodeURIComponent(p))).items,
    renderLive: async (p, text, unchanged, force, outside = false) => {
      if (outside) {
        const r = await call("POST", "/api/render", { path: "", text, outside: true });
        api.lastRender = { live: true, kept: 0, rendered: 1, seconds: r.seconds, warnings: r.warnings };
        return r.html;
      }
      if (!/\.(md|markdown)$/i.test(p)) { api.lastRender = { live: true, kept: 0, rendered: 0 }; return ""; }
      if (!force && lastHtml[p] && lastHtml[p].text === text) { api.lastRender = lastHtml[p].stats; return lastHtml[p].html; }
      const r = await call("POST", "/api/render", { path: p, text });
      api.lastRender = { live: true, kept: 0, rendered: 1, seconds: r.seconds, warnings: r.warnings };
      lastHtml[p] = { text, html: r.html, stats: api.lastRender };
      return r.html;
    },
    exports: async () => { try { return (await call("GET", "/api/formats")).formats; } catch { return F.exports; } },      // an older core has no such answer
    // The versions of a text (js/history.js): {versions, keeps, more}, newest first, in pages: `before`, the id of the last one there is; the text of one; the window's own text kept as one; a name
    history: (p, before) => call("GET", "/api/history?path=" + encodeURIComponent(p) + (before ? "&before=" + encodeURIComponent(before) : "")),
    historyText: (p, id) => call("GET", "/api/history/text?path=" + encodeURIComponent(p) + "&id=" + encodeURIComponent(id)),
    keepVersion: (p, text) => call("POST", "/api/history", { path: p, text }), nameVersion: (p, id, name) => call("PUT", "/api/history/name", { path: p, id, name }),
    useGit: p => call("POST", "/api/history/git", { path: p }),                  // starts a repository in the project's folder, after the person said so
    checks: async () => ({ note: "Checks are not connected to the core yet.", items: [] }),
    words: async () => { try { const r = await fetch("words/en.json"); return r.ok ? await r.json() : F.words.en; } catch { return F.words.en; } },      // what the first window says
    // The programs pdfmd can use (js/setup.js): the list with its folder and queue; what of it is on this computer (slower: each one is started once); the downloads
    programs: () => call("GET", "/api/programs"), programsFound: () => call("GET", "/api/programs/found"), programsQueue: () => call("GET", "/api/programs/queue"),
    getPrograms: ids => call("POST", "/api/programs", { get: ids }),    // by their ids, never an address. 409 `needs`, 507 `no-room`
    stopProgram: id => call("DELETE", "/api/programs?id=" + encodeURIComponent(id)),
    placeProgram: (id, path) => call("PUT", "/api/programs/place", { id, path }),         // {state: yours|old|other, version, file}: one that a person has already
    programsFolder: path => call("PUT", "/api/programs/folder", { path }),
    syntaxes: async () => { try { const r = await fetch("syntax/syntaxes.json"); return r.ok ? await r.json() : null; } catch { return null; } },   // the table the editor colours by (a static file of the page)
    build: (opts, onLine) => {
      const t0 = performance.now();
      return (async () => {
        try {
          const request = opts.keep === false ? { ...(opts.outside ? { outside: opts.outside } : { file: opts.file }), format: opts.format, keep: false }
            : opts.format ? { file: opts.file, format: opts.format, output: opts.output, replace: !!opts.replace }
            : { file: opts.file, engine: opts.engine || "" };
          if (opts.chapters) request.chapters = opts.chapters;
          if (opts.linked && opts.format) request.linked = true;
          if (opts.program && opts.format) request.program = opts.program;
          if (opts.run && opts.outside) request.run = opts.run;        // the results of one run stay together
          job = call("POST", "/api/build", request).then(a => a.job, e => {
            if (opts.format || e.code !== "build_running" || !e.answer.job) throw e;             // the page was loaded again, or another window builds
            onLine("A build was already running: these are its lines. Build again for what changed since.");
            return e.answer.job;
          });
          const id = await job; if (opts.started) opts.started();
          const r = await follow(id, onLine), output = r.pdf || ((r.result && r.result.outputs || [])[0] || {}).path || "";
          return { undo: r.undo, linked: r.linked || [], leftOut: r.left_out || {}, kept: r.kept || null, ...(opts.keep === false ? { result: r.result } : {}), ok: r.ok, failed: !r.ok, stopped: !!r.stopped, message: r.error ? r.error.message : "", summary: r.error ? r.error.summary || "" : (r.result && r.result.notice || {}).summary || "", place: r.place || null, engine: ((r.result && r.result.engine) || {}).used || "", instead: !r.error && ((r.result && r.result.notice) || {}).id === "engine-fallback", output, outputs: r.outputs || [], shown: !!r.pdf,
                   seconds: (r.result && r.result.timings && r.result.timings.total_s) || (performance.now() - t0) / 1000 };
        } catch (e) { return { ok: false, failed: true, message: e.message, summary: e.message, place: null, output: "", seconds: 0, code: e.code, exists: e.answer && e.answer.exists }; }
        finally { job = null; }
      })();
    },
    stopBuild: async () => { const id = await (job || Promise.resolve(null)).catch(() => null); if (id) await call("DELETE", "/api/job/" + id); },
  };
  const choose = name => (...args) => probe.then(isLive => (isLive && live[name] ? live[name] : fixture[name])(...args));

  // ---- the API: one function per planned endpoint -----------------------------------------------------------------------------
  const demoBuilt = Object.create(null);
  // The first window's demo: nothing is on this computer, and a download is a number that grows at every look
  const MB = 1e6, demoFolder = { path: "~/Programs", short: "~/Programs", free: 41000 * MB, writable: true, plain: true }, demoQueue = [];
  const demoRow = (id, goal, name, start, download, disk, needs = []) => ({ id, goal, name, start, needs, path: id + "-path", size: { download: download * MB, disk: disk * MB }, fetchable: true });
  const demoPrograms = [demoRow("pandoc", "base", "Pandoc", "ticked", 46, 251), demoRow("git", "base", "Git", "shown", 38, 110), demoRow("typst", "pdf", "Typst", "ticked", 22, 45, ["pandoc"]), demoRow("tectonic", "pdf", "Tectonic", "shown", 20, 60, ["pandoc"])];
  const demoList = () => ({ queue: demoQueue.map(q => ({ ...q })) });
  const demoStep = () => {
    const q = demoQueue.find(x => x.state === "fetching") || demoQueue.find(x => x.state === "waiting"); if (!q) return;
    q.state = "fetching"; q.done = Math.min(q.total, q.done + 4 * MB); if (q.done === q.total) q.state = "done";
  };
  const demoDeleted = []; let demoGit = false; const demoKept = Object.create(null), demoVersions = p => (demoKept[p] = demoKept[p] || (p === "report.md" ? F.history.versions : []).map(({ ago, ...v }) => ({ ...v, when: new Date(Date.now() - ago * 6e4).toISOString() })));
  const fixture = {
    project: () => later(F.project),                                   // GET /project
    lastTabs: () => later({ open: [], front: null }), keepTabs: () => later({}), dropUnsaved: () => later({}),      // the demo opens as it is
    webPicture: () => Promise.reject(new Error("pdfmd fetches them, and it does not run here")),
    mdz: () => later(null), linkMdz: () => later({ path: null, why: "" }), openLinkMdz: () => Promise.reject(new Error("pdfmd opens outside links, and it does not run here")), allowMdz: () => later(null), saveMdz: () => later(null), closeMdz: () => later(null),       // /api/mdz: the demo is a folder
    sharePlan: c => later({ name: "report.mdz", source: "report.md", folder: "", total_bytes: 48200, excluded_used: [], warnings: [], code: [], rows: [{ name: "pictures", kind: "pictures", choice: "all", options: ["all", "used", "none"], size_bytes: 41000, files: ["images/setup.png"] },
      { name: "images", kind: "folder", choice: c.without.includes("images") ? "out" : "in", options: ["in", "out"], size_bytes: 41000, files: ["images/setup.png"], left_out: c.without.includes("images") ? ["images/setup.png"] : [], always: [] },
      { name: "./", kind: "folder", choice: "in", options: ["in", "out"], size_bytes: 7200, files: ["report.md"], left_out: [], always: ["report.md"] }] }),
    share: () => later({ ok: true, name: "report.mdz", size: 48200, check: { ok: true, skipped: false, says: "" }, error: null }), sharedUrl: () => later(null),       // /api/share: the demo writes no file
    hints: () => later(store.get("hints", [])),                                                       // GET /hints: the first-time explanations this person has read
    pdfState: () => later(null), savePdf: () => later(null), copyPdf: () => later(null),       // /api/pdf: the demo keeps no marks
    seeHint: id => { store.set("hints", id ? [...store.get("hints", []), id] : []); return later({}); },  // PUT /hints {seen}
    chooseMain: name => later(Object.assign(F.project, { main: name || F.project.mainByRule || F.project.main, mainByRule: F.project.mainByRule || F.project.main, mainPinned: !!name })),       // PUT /project {main}; null = no pin
    readFile: p => later(F.files[p]),                                  // GET /file?path=
    peekFile: p => later(F.files[p]),
    deleteFile: (path, sure) => {
      const { text } = F.files[path], row = F.project.tree.find(n => n.name === path);
      if (text && sure !== text) return Promise.reject(Object.assign(new Error("ask first"), { status: 409, code: "sure", answer: { hash: text } }));
      demoDeleted.push({ path, text, row }); delete F.files[path]; F.project.tree = F.project.tree.filter(n => n !== row);
      return later({ path, bin: !!text, back: String(demoDeleted.length - 1) });
    },
    putFileBack: id => { const { path, text, row } = demoDeleted[id]; F.files[path] = { text }; F.project.tree.push(row); return later({ path }); },
    update: () => later({}),
    createFile: (name, text = "") => { F.files[name] = { text }; if (!F.project.tree.some(n => n.name === name)) F.project.tree.push({ name, kind: "markdown" }); F.outline[name] = F.outline[name] || []; F.preview[name] = F.preview[name] || ""; return later({ ok: true }); },   // POST /file (new)
    writeFile: (p, text) => { F.files[p].text = text; return later({ ok: true, mtime: new Date().toISOString() }); },   // PUT /file (409 on a newer mtime)
    fileIcons: () => later(F.fileIcons),                               // fileicons.json, as syntaxes
    words: () => later(F.words.en),                                    // words/en.json, as syntaxes
    programs: () => later({ system: "windows", folder: demoFolder, drives: [], programs: demoPrograms, ...demoList() }), programsFound: () => later({ found: {} }),      // /api/programs
    programsQueue: () => { demoStep(); return later(demoList()); }, placeProgram: () => later({ state: "other", file: "" }), programsFolder: () => later(demoFolder),
    getPrograms: ids => { demoPrograms.filter(p => ids.includes(p.id)).forEach(p => demoQueue.push({ id: p.id, state: "waiting", done: 0, total: p.size.download })); return later(demoList()); },
    stopProgram: id => { const at = demoQueue.findIndex(q => q.id === id); if (at >= 0) demoQueue.splice(at, 1); return later(demoList()); },
    commands: () => later(F.commands),                                 // commands.json, as syntaxes
    document: () => later(null),                                       // GET /document?path=
    outline: p => later(F.outline[p] || []),                           // GET /outline?path=
    // POST /render {file,text,mode:"live"}. Only the blocks that the edit touches are rendered anew; every other block keeps pandoc's own HTML (a
    // shifted line number is all that changes), which is what the core will do too: a render costs what changed, not what the file holds.
    renderLive: (p, text, unchanged) => { const r = partial(p, text, unchanged); api.lastRender = r.stats; return later(r.html); },
    exports: () => later(F.exports),                                   // GET /formats
    settingsSchema: () => later(schema.map(s => ({ ...s, platforms: OURS(s.key) ? ["macos", "windows", "linux", "browser"] : ["macos"] }))),   // GET /settings/schema
    settings: () => later(Object.fromEntries(schema.map(s => [s.key, store.get("set." + s.key, s.default)]))),                                  // GET /settings
    validate,                                                          // (client-side: the same schema, the same test cases as pdfmd's)
    setSetting: (key, raw) => { const r = validate(key, raw); if (r.value != null) store.set("set." + key, r.value); return later(r); },          // PUT /settings/KEY
    clearSetting: key => store.set("set." + key, undefined),                    // back to the default, also when a later version has another one
    // GET /history?path=, GET /history/text, POST /history, PUT /history/name: the sample's versions, with the text of each; `ago`: how many minutes old
    history: p => later({ versions: demoVersions(p).map(({ body, ...v }) => ({ ...v })), more: false, keeps: { copies: true, minutes: 15, beforeBuild: true, failed: null, branch: demoGit ? "pdfmd/history" : null, offerGit: !demoGit } }),
    useGit: p => { demoGit = true; return later({ path: p, kept: false, version: null, keeps: { failed: null, warning: null } }); },
    historyText: (p, id) => { const v = demoVersions(p).find(v => v.id === id); return v ? later({ text: v.body }) : Promise.reject(Object.assign(new Error("No version matches that id."), { status: 404 })); },
    keepVersion: (p, text) => {
      const all = demoVersions(p), same = all[0] && all[0].body === text, v = same ? all[0] : { id: "copy:" + (all.length + 1), when: new Date().toISOString(), source: "copy", title: null, text: true, build: null, body: text,
        change: all[0] ? AppHistoryDiff.summary(all[0].body, text, AppOutline.headings) : { what: "first", heading: null } };
      if (!same) all.unshift(v); const { body, ...version } = v; return later({ path: p, kept: !same, version, keeps: { failed: null, warning: null } });
    },
    nameVersion: (p, id, name) => { const v = demoVersions(p).find(v => v.id === id); v.title = name || null; const { body, ...version } = v; return later({ path: p, version }); },
    checks: () => later(F.checks),                                     // GET /checks  (pdfmd --check --json, S1)
    syntaxes: () => later(F.syntaxes),                                 // syntax/syntaxes.json: a page opened from disk cannot fetch it, so the fixtures carry it
    attach: r => later({ path: r.folder + "/" + r.name, link: r.folder + "/" + r.name, copied: true }),        // POST /attach
    built: p => later({ pdf: demoBuilt[p] || null, made: "1", older: false }),                      // GET /built?path=
    pdfUrl: () => "fixtures/report.pdf",
    build: (opts, onLine) => new Promise(resolve => {                  // POST /build  then  GET /job/ID/events (server-sent events)
      if (opts.format) {                                                 // the demo writes nothing: it answers as the core would, and the file is in its list
        const there = F.project.tree.some(n => n.name === opts.output);
        if (opts.output === opts.file || there && !opts.replace) return setTimeout(() => resolve({ ok: false, failed: true, seconds: 0, code: there && opts.output !== opts.file ? "exists" : "output_is_source", exists: opts.output !== opts.file && opts.output, message: opts.output + (opts.output === opts.file ? " is the document itself: choose another name" : " is there already") }), 1);
        if (opts.started) opts.started(); onLine("OK    " + opts.file + " > " + opts.output); if (!there) F.project.tree.push({ name: opts.output, kind: "other" });
        return setTimeout(() => resolve({ ok: true, seconds: 0.1, output: opts.output, outputs: [opts.output] }), 60);
      }
      const lines = [...F.build.lines]; if (opts.engine) lines[0] = `$ pdfmd ${opts.file} -t pdf -e ${opts.engine}`;
      let i = 0; const t0 = performance.now();
      const tick = () => { if (i < lines.length) { onLine(lines[i++]); setTimeout(tick, 260); } else resolve({ ok: true, seconds: (performance.now() - t0) / 1000, output: (demoBuilt[opts.file] = opts.file.replace(/\.md$/, ".pdf")) }); };
      tick();
    }),
    stopBuild: () => later(null),
    search: (q, texts) => { const out = []; const needle = q.toLowerCase(); if (!needle) return later([]);
      for (const [file, text] of Object.entries(texts)) text.split("\n").forEach((line, i) => { const at = line.toLowerCase().indexOf(needle); if (at >= 0) out.push({ file, line: i + 1, text: line, at, len: q.length }); });
      return later(out); },                                            // GET /search?q=
  };
  window.api = {
    store,
    themes: F.themes,                                                   // the colours of themes/*.cottheme, by name
    standIn: (n, t) => standIn(n, t),
    validate: fixture.validate,
    pdfUrl: async p => ((await probe) ? "/api/raw?path=" + encodeURIComponent(p) + "&v=" + Date.now() : fixture.pdfUrl()),   // a PDF of the project, else the demo's
    resultText: id => call("GET", "/api/result?text=1&id=" + encodeURIComponent(id)),
    resultBytes: async (id, file) => {
      const query = new URLSearchParams({ id });
      if (file) query.set("file", file);
      const response = await fetch("/api/result?" + query, { credentials: "same-origin" });
      if (!response.ok) throw new Error(response.statusText);
      return response.arrayBuffer();
    },
    resultZip: id => "/api/result?zip=1&id=" + encodeURIComponent(id),      // the result with its pictures or pages, for a link that downloads
    // Files from outside the project: a File of the browser goes to the server as its bytes. With `id` it is a picture for that Markdown file.
    pastePicture: async (file, options) => {
      const response = await fetch("/api/paste-picture?" + new URLSearchParams(options), { method: "POST", credentials: "same-origin", body: file });
      const answer = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(answer.error || response.statusText);
      return answer;
    },
    takeOutside: async (file, name = file.name, id = "", copy = false) => {
      const query = new URLSearchParams(copy ? { name, copy: "1" } : id ? { name, id } : { name });
      const response = await fetch("/api/outside?" + query, { method: "POST", credentials: "same-origin", body: file });
      const answer = await response.json();
      if (!response.ok) throw Object.assign(new Error(answer.error), { status: response.status, code: answer.code, answer });
      return answer;
    },
    wordStart: (file, automatic, cacheMiB) => call("POST", "/api/word-page", { file, automatic, cacheMiB }),
    wordLimit: limit => call("PUT", "/api/word-cache", { limit }),
    wordClear: () => call("DELETE", "/api/word-cache"),
    wordRender: id => call("PUT", "/api/word-page", { id }),
    wordCancel: id => call("DELETE", "/api/word-page?id=" + encodeURIComponent(id)),
    trays: body => call("POST", "/api/pdf-trays", body),
    traySource: id => "/api/outside?tray=" + encodeURIComponent(id),
    trayDownload: id => "/api/result?id=" + encodeURIComponent(id),
    takeTray: async file => {
      const response = await fetch("/api/outside?tray=1&name=" + encodeURIComponent(file.name), {
        method: "POST", credentials: "same-origin", body: file
      });
      const answer = await response.json();
      if (!response.ok) throw Error(answer.error);
      return answer;
    },
    outside: () => call("GET", "/api/outside"),
    outsideSample: id => call("GET", "/api/outside?sample=" + encodeURIComponent(id)),
    dropOutside: id => call("DELETE", "/api/outside?id=" + encodeURIComponent(id)),
    undoExports: ids => call("POST", "/api/undo", { ids }),
    saveResult: (id, output, again) => call("POST", "/api/result", { id, output, again }),
    keepResults: n => call("PUT", "/api/result", { keep: n }),         // how many conversions keep their downloads, also in the person's own setup
    discardResult: id => call("DELETE", "/api/result?id=" + encodeURIComponent(id)),
    rawUrl: async p => (await probe) ? "/api/raw?path=" + encodeURIComponent(p) : null,   // GET /api/raw: a picture or a PDF of the project, as it is (null: the demo has none)
    linkFileUrl: id => "/api/link?id=" + encodeURIComponent(id),       // GET /api/link?id=TOKEN: an allowed outside picture or PDF, read only
    stoppable: () => probe,                                             // the build runs in the core, which can end it
    live: () => probe,                                                  // true when the core answers
    fileVersion: p => versions[p] ?? null,
    chooseLineEnding: (p, end) => { wanted[p] = { ...wanted[p], convertLineEnding: end }; },                // the next save gives it to every line
    chooseEncoding: (p, encoding) => { wanted[p] = { ...wanted[p], convertEncoding: encoding }; },          // utf-8, or utf-8-sig with a BOM; the next save writes it so
    encodingOf: p => (versions[p] && versions[p].encoding) || "",
    // A file that is not UTF-8: its text in an encoding, for a look; and that text written in its place, as UTF-8.
    readAs: (p, encoding) => call("GET", "/api/file?path=" + encodeURIComponent(p) + "&encoding=" + encodeURIComponent(encoding)),
    convertFile: (p, read) => call("PUT", "/api/file", { path: p, text: read.text, hash: read.hash, lineEnding: read.lineEnding, convertEncoding: "utf-8" }, quick()),
    lineEnds: p => (versions[p] && versions[p].lineEnding ? versions[p].mixedLineEndings ? ["crlf", "lf"] : [versions[p].lineEnding] : []),        // the kinds in the file; none = not known
    restoreFileVersion: (p, version) => { if (version !== null) versions[p] = version; },
  };
  for (const name of Object.keys(fixture)) if (!(name in window.api)) window.api[name] = choose(name);
})();
