// PLACES of a text as people write them. The Mac's editor has the same rules in Places.swift; tests/fixtures/place-cases.json holds the cases both run.
// Pure functions, no page.
(function (root) {
  "use strict";
  // "120" is that line, "120:5" its fifth character, "-1" the last line. A text with fewer lines gives its last one, or its first. null = no place.
  function read(text, lines) {
    const m = /^(-?[0-9]{1,9})(?::([0-9]{1,9}))?$/.exec(text.trim()); if (!m) return null;
    const n = Number(m[1]);
    return { line: Math.min(Math.max(n < 0 ? lines + 1 + n : n, 1), lines), column: Math.max(Number(m[2] || 1), 1) };
  }
  // Where the character of that number starts in a line; past the line's end, the end. An emoji is one character.
  function offset(column, line) {
    let at = 0, left = column - 1;
    const parts = root.Intl && Intl.Segmenter ? new Intl.Segmenter(undefined, { granularity: "grapheme" }).segment(line) : Array.from(line, segment => ({ segment }));
    if (left > 0) for (const p of parts) { at += p.segment.length; if (!--left) break; }
    return at;
  }
  root.AppPlaces = { read, offset };
})(typeof window === "undefined" ? globalThis : window);
