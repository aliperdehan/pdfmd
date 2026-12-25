// WHAT IS MARKED AT THE CARET: the bracket beside it with its partner, and the other places of a selected word. The Mac's editor has the same rules in
// Pairs.swift; tests/fixtures/pair-cases.json holds the cases both run. `slice(from, to)` gives a part of the text. Pure functions, no page.
(function (root) {
  "use strict";
  const OPEN = "([{", CLOSE = ")]}", LETTER = /[\p{L}\p{N}\p{M}]/u;
  // The places of both brackets, or null. The one before the caret goes first, since it was typed last; each kind counts for itself; `limit` = how far to look (0 = to the end).
  function bracket(slice, length, caret, limit) {
    for (const at of [caret - 1, caret]) {
      if (at < 0 || at >= length) continue;
      const own = slice(at, at + 1), i = OPEN.indexOf(own), j = CLOSE.indexOf(own), far = limit > 0 ? limit : length;
      if (i < 0 && j < 0) continue;
      const step = i < 0 ? -1 : 1, other = i < 0 ? OPEN[j] : CLOSE[i], from = step > 0 ? at + 1 : Math.max(0, at - far), text = slice(from, step > 0 ? Math.min(length, from + far) : at);
      for (let k = step > 0 ? 0 : text.length - 1, open = 1; k >= 0 && k < text.length; k += step) {
        if (text[k] === own) open++; else if (text[k] === other && !--open) return [at, from + k];
      }
    }
    return null;
  }
  const alone = (slice, length, from, to) => !LETTER.test([...slice(Math.max(0, from - 2), from)].pop() || "") && !LETTER.test([...slice(to, Math.min(length, to + 2))][0] || "");
  // What is selected, when it is a word or several in one line; else "".
  function word(slice, length, from, to) {
    const text = slice(from, to), all = [...text.slice(0, 2)], end = [...text.slice(-2)];
    return text && !/[\r\n]/.test(text) && LETTER.test(all[0]) && LETTER.test(end.pop()) && alone(slice, length, from, to) ? text : "";
  }
  // Where else the word stands between two places, as a whole word; `except` = where it is selected.
  function same(word, slice, length, from, to, except) {
    const text = slice(from, to), out = [];
    for (let k = text.indexOf(word); k >= 0; k = text.indexOf(word, k)) {
      const at = from + k;
      if (!alone(slice, length, at, at + word.length)) { k++; continue; }
      if (at !== except) out.push(at);
      k += word.length;
    }
    return out;
  }
  root.AppPairs = { bracket, word, same };
})(typeof window === "undefined" ? globalThis : window);
