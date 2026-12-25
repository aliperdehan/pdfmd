// WHAT THE STATUS BAR COUNTS in a text. The Mac's editor has the same rules in Counts.swift; tests/fixtures/count-cases.json holds the cases both run.
// A word is a run without white space that has a letter or a digit, so # and --- are none; a character is what a person sees as one (an emoji, a letter with
// its accent, a line end). Pure functions, no page.
(function (root) {
  "use strict";
  const SPACE = 1, WORD = 2, JOINS = 4, SIGN = 8;     // JOINS: may be one character with its neighbours; SIGN: such a one that always belongs to the letter before it
  let kinds = null;
  function table() {
    if (kinds) return kinds;
    kinds = new Uint8Array(65536);
    const word = /[\p{L}\p{N}]/u, joins = /[\p{M}\p{Cf}\p{Extended_Pictographic}\u0e33\u0eb3\uff9e\uff9f\u1100-\u11ff\ua960-\ua97f\ud7b0-\ud7ff]/u, sign = /\p{M}/u;
    const linker = c => [0x94d, 0x9cd, 0xacd, 0xb4d, 0xc4d, 0xd4d].includes(c) || c >= 0x1000 && c <= 0x109f || c >= 0x1a00 && c <= 0x1aaf || c >= 0xaa60 && c <= 0xaa7f;      // joins the next letter too, or stands alone
    for (let c = 0; c < 65536; c++) {
      if (c >= 0xd800 && c <= 0xdfff) { kinds[c] = JOINS | (c < 0xdc00 && c !== 0xd834 && !(c >= 0xd83c && c <= 0xd83e) ? WORD : 0); continue; }      // musical signs, emoji
      const s = String.fromCharCode(c);
      kinds[c] = (word.test(s) ? WORD : 0) | (c >= 0x300 && joins.test(s) ? JOINS : 0) | (sign.test(s) && !linker(c) ? SIGN : 0);
    }
    for (const [a, b] of [[9, 13], [32, 32], [0x85, 0x85], [0xa0, 0xa0], [0x1680, 0x1680], [0x2000, 0x200a], [0x2028, 0x2029], [0x202f, 0x202f], [0x205f, 0x205f], [0x3000, 0x3000]]) kinds.fill(SPACE, a, b + 1);
    return kinds;
  }
  const segments = root.Intl && Intl.Segmenter ? new Intl.Segmenter(undefined, { granularity: "grapheme" }) : null;
  function seen(s) {                                  // the characters of a short text; an old browser takes accents and joiners into account only
    let n = 0;
    if (segments) for (const _ of segments.segment(s)) n++; // eslint-disable-line no-unused-vars
    else n = s.replace(/\u200d./gu, "").replace(/\p{M}/gu, "").replace(/\r\n/g, "\n").replace(/./gsu, "x").length;
    return n;
  }
  // A count that goes on: `add(text, from, most)` counts about that many units more and says where it stopped (never inside a character).
  function counter() {
    const k = table(); let inWord = false;
    const c = {
      breaks: 0, words: 0, characters: 0,
      add(text, from = 0, most = Infinity) {
        let to = Math.min(text.length, from + most);
        while (to > from && to < text.length && ((k[text.charCodeAt(to)] | k[text.charCodeAt(to - 1)]) & JOINS || text.charCodeAt(to - 1) === 13)) to++;
        for (let at = from; at < to; at++) {
          const unit = text.charCodeAt(at), kind = k[unit];
          if (kind & SPACE) inWord = false; else if (kind & WORD && !inWord) { inWord = true; c.words++; }
          if (unit === 10) { c.breaks++; if (at && text.charCodeAt(at - 1) === 13) continue; }
          if (!(kind & JOINS)) { c.characters++; continue; }
          if (at > from && k[text.charCodeAt(at - 1)] & JOINS) continue;                 // counted with the first of its run
          let end = at, signs = SIGN; while (end < to && k[text.charCodeAt(end)] & JOINS) signs &= k[text.charCodeAt(end++)];
          if (signs && at && k[text.charCodeAt(at - 1)] & WORD) continue;                 // accents on a letter: the letter is counted
          const a = Math.max(at - 1, 0), b = Math.min(end + 1, text.length);              // with a neighbour on each side, which is counted by itself
          c.characters += seen(text.slice(a, b)) - (at - a) - (b - end);
        }
        return to;
      },
    };
    return c;
  }
  function count(text) { const c = counter(); c.add(text); return c; }
  // The lines that a part of a text has: one that ends with its line's end has no line more.
  const lines = (c, text) => c.breaks + (text && !text.endsWith("\n") ? 1 : 0);
  root.AppCounts = { counter, count, lines };
})(typeof window === "undefined" ? globalThis : window);
