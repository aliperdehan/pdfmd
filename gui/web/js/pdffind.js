// WORDS IN A PDF. A page's text comes from pdf.js in pieces (`items`: {str, hasEOL}); a search goes over them as one text, as a person reads it: capitals and small letters are
// the same, a ligature is its letters, any run of blanks or a line's end is one space, and a word divided at a line's end is whole. A match is where it begins and ends
// in the pieces: [piece, letter, piece, letter], the last one after its end. Pure functions, no page.
(function (root) {
  "use strict";
  // {text, piece, letter}: the text to look in, and for each of its letters where it stands. `divided` = keep the hyphen at a line's end (a search for one).
  function index(items, divided) {
    let text = ""; const piece = [], letter = [];
    const put = (s, i, k) => { for (const c of s) { if (c === " " && (!text || text.endsWith(" "))) continue; text += c; for (let n = 0; n < c.length; n++) { piece.push(i); letter.push(k); } } };
    items.forEach(({ str, hasEOL }, i) => {
      let k = 0; for (const c of str) { put(/\s/.test(c) ? " " : c === "\u00ad" ? "" : c.normalize("NFKC").toLowerCase(), i, k); k += c.length; }
      if (!hasEOL) return;
      const next = items.slice(i + 1).find(n => n.str.trim());
      if (/\p{L}-$/u.test(text) && next && /^\s*\p{Ll}/u.test(next.str)) { if (!divided) { text = text.slice(0, -1); piece.pop(); letter.pop(); } } else put(" ", i, str.length);
    });
    return { text, piece, letter };
  }
  const plain = query => query.normalize("NFKC").toLowerCase().replace(/\s+/g, " ");
  // Every place of the query in a page's pieces.
  function all(items, query) {
    const q = plain(query), found = []; if (!q.trim()) return found;
    const { text, piece, letter } = index(items, q.includes("-"));
    for (let at = text.indexOf(q); at >= 0; at = text.indexOf(q, at + q.length)) {
      const last = at + q.length - 1, c = items[piece[last]].str.codePointAt(letter[last]); found.push([piece[at], letter[at], piece[last], letter[last] + (c === undefined ? 0 : c > 0xffff ? 2 : 1)]);
    }
    return found;
  }
  root.AppPdfFind = { all, index };
})(typeof window === "undefined" ? globalThis : window);
