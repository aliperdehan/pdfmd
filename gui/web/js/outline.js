// THE OUTLINE of a text: its headings, `[{level, title, line}]`. The rule is the server's (`headings` in lib/pdfmd_serve/core.py) and the Mac editor's
// (gui/mac/Sources/Editor/Outline.swift); tests/fixtures/outline-cases.json holds the cases all three run. A client works it out itself because it
// follows the typing, and the text is not on disk yet.
(function (root) {
  "use strict";
  function headings(text) {
    const out = [], lines = text.split(/\r\n|\n/); let from = 0, fence = null;
    // the front matter: blank lines may stand above it, and a blank line right below `---` makes that a horizontal rule
    const top = lines.findIndex(l => l.trim());
    if (/^---\s*$/.test(lines[top] || "") && (lines[top + 1] || "").trim()) for (let i = top + 1; i < lines.length; i++) if (/^(---|\.\.\.)\s*$/.test(lines[i])) { from = i + 1; break; }
    for (let i = from; i < lines.length; i++) {
      const mark = /^\s{0,3}(`{3,}|~{3,})/.exec(lines[i]);
      if (mark) { if (!fence) fence = mark[1][0]; else if (fence === mark[1][0]) fence = null; continue; }
      const m = !fence && /^\s{0,3}(#{1,6})\s+(.*?)(?:\s+#+)?\s*$/.exec(lines[i]);
      if (m) out.push({ level: m[1].length, title: m[2].trim(), line: i + 1 });
    }
    return out;
  }
  root.AppOutline = { headings };
})(typeof window === "undefined" ? globalThis : window);
