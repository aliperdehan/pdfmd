// FIND AND REPLACE: what is found, and what stands in its place. The Mac's editor has the same rules in Find.swift; tests/fixtures/find-cases.json holds the
// cases both run. Plain text is looked for as it was typed; a regular expression is the browser's own (on the Mac: ICU's), with ^ and $ at every line and \R for
// any line end. Pure functions, no page.
(function () {
"use strict";
function rules(root) {
  const LETTER = /[\p{L}\p{N}\p{M}]/u;
  // {text, regex, case, word} -> {re} or {error}
  function compile(q) {
    if (!q.text) return { re: null };
    const flags = "gm" + (q.case ? "" : "i");
    if (!q.regex) return { re: new RegExp(q.text.replace(/[\\^$.*+?()[\]{}|\/]/g, "\\$&"), flags + "u") };
    let source = "", inside = false;
    for (let i = 0; i < q.text.length; i++) {
      const c = q.text[i], next = q.text[i + 1];
      if (c === "\\" && next !== undefined) { source += next === "R" && !inside ? "(?:\\r\\n|[\\n\\v\\f\\r\\u0085\\u2028\\u2029])" : c + next; i++; continue; }
      if (c === "[") inside = true; else if (c === "]") inside = false;
      source += c;
    }
    let error = null;
    for (const more of ["u", ""]) { try { return { re: new RegExp(source, flags + more) }; } catch (e) { error = error || e; } }      // without "u" an escape that means nothing is allowed
    return { error: String(error.message).replace(/^Invalid regular expression: (\/.*\/\w*: )?/, "") };
  }
  const last = s => [...s.slice(-2)].pop() || "", first = s => [...s.slice(0, 2)][0] || "";
  // A whole word: where the match begins or ends with a letter, none stands beside it (so C++ is one too).
  const whole = (text, a, b) => a === b || !(LETTER.test(first(text.slice(a, a + 2))) && LETTER.test(last(text.slice(Math.max(0, a - 2), a)))
    || LETTER.test(last(text.slice(Math.max(a, b - 2), b))) && LETTER.test(first(text.slice(b, b + 2))));
  // Every place between `from` and `to`: [start, end, groups]; `most` = how many at most (0 = all).
  function all(q, text, from = 0, to = text.length, most = 0) {
    const { re } = compile(q), out = [];
    if (!re) return out;
    re.lastIndex = from;
    for (let m; (m = re.exec(text));) {
      const a = m.index, b = a + m[0].length;
      if (a > to || b > to) break;
      if (b === a) re.lastIndex = b + (text.codePointAt(b) > 0xffff ? 2 : 1);      // an empty match does not stand still
      if (q.word && !whole(text, a, b)) { if (b > a) re.lastIndex = a + (text.codePointAt(a) > 0xffff ? 2 : 1); continue; }
      out.push([a, b, m]);
      if (most && out.length >= most) break;
    }
    return out;
  }
  // What a match becomes. In a regular expression $1 to $99 and ${name} are its groups, $0 or $& the whole of it, \n a line end, \t a tab, \\ and \$ the signs themselves.
  function put(q, by, m) {
    if (!q.regex) return by;
    return by.replace(/\\([\s\S])|\$(?:(\d{1,2})|(&)|\{([^}]*)\})/g, (all, escaped, number, amp, name) => {
      if (escaped !== undefined) return { n: "\n", t: "\t" }[escaped] || escaped;
      if (amp) return m[0];
      if (name !== undefined) return m.groups && name in m.groups ? m.groups[name] || "" : all;
      if (+number < m.length) return m[+number] || "";
      return number.length === 2 && +number[0] < m.length ? (m[+number[0]] || "") + number[1] : all;
    });
  }
  // Every match with what it becomes: [{from, to, insert}], in the order of the text.
  const changes = (q, by, text, from, to) => all(q, text, from, to).map(([a, b, m]) => ({ from: a, to: b, insert: put(q, by, m) }));
  // The number of the line each place stands in; the places go up.
  function lines(text, places) {
    let line = 1, at = 0;
    return places.map(p => { for (let n; (n = text.indexOf("\n", at)) >= 0 && n < p; at = n + 1) line++; return line; });
  }
  root.AppFind = { compile, all, put, changes, lines };
  return root.AppFind;
}
// The same rules in a worker: a search there leaves the page free, and one that does not end can be stopped. {id, q, text, by?} is asked; {id, error} or
// {id, places: start and end of every match} or {id, changes} comes back. The worker is made from the text of the functions: it waits for no server.
function answers(root) {
  root.onmessage = e => {
    const { id, q, text, by } = e.data, F = root.AppFind, { error } = F.compile(q);
    if (error) return root.postMessage({ id, error });
    if (by !== undefined) return root.postMessage({ id, changes: F.changes(q, by, text) });
    const found = F.all(q, text), places = new Uint32Array(found.length * 2);
    found.forEach(([a, b], i) => { places[2 * i] = a; places[2 * i + 1] = b; });
    root.postMessage({ id, places }, [places.buffer]);
  };
}
rules(typeof window === "undefined" ? globalThis : window).source = `"use strict";(${rules})(self);(${answers})(self);`;
})();
