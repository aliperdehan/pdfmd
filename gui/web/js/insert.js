// INSERT AND FORMAT: what one of these commands does to the text. Pure functions, no page. What a command puts in stands in commands.json, for every client:
//   text    the template; "¦" is where the cursor goes, "§" where the selected text goes in one that does not wrap
//   wraps   the selection goes between what stands left and right of "¦"; around marks that are there already, the command takes them off
//   block   it stands on lines of its own: blank lines are added where the text around needs them
//   lines   goes in front of every selected line; when all of them have it, it is taken away
//   heading makes the line a heading of this level (0 = plain text)
// The Mac editor does the same (gui/mac/Sources/Editor/Insert.swift); tests/fixtures/insert-cases.json holds the cases both run.
(function (root) {
  "use strict";
  const lineStart = (text, at) => text.lastIndexOf("\n", at - 1) + 1, lineEnd = (text, at) => { const e = text.indexOf("\n", at); return e < 0 ? text.length : e; };

  // Blank lines that a block needs before `from` and after `to`.
  function room(text, from, to) {
    const start = lineStart(text, from), end = lineEnd(text, to), before = text.slice(start, from).trim(), after = text.slice(to, end).trim();
    const above = start > 0 && text.slice(lineStart(text, start - 1), start - 1).trim(), below = end < text.length && text.slice(end + 1, lineEnd(text, end + 1)).trim();
    return [before ? "\n\n" : above ? "\n" : "", after ? "\n\n" : below ? "\n" : ""];
  }

  // `last` = what this command's edit gave as `last` when it was the one before in this text (else null): the same command again, in what it put in, takes it out.
  // Answers {from, to, put, selFrom, selTo, last}: replace from..to by `put`, then select selFrom..selTo.
  function edit(command, text, from, to, last) {
    const chosen = text.slice(from, to);
    if (command.heading !== undefined) {
      const start = lineStart(text, from), end = lineEnd(text, from), put = (command.heading ? "#".repeat(command.heading) + " " : "") + text.slice(start, end).replace(/^#{1,6}\s+/, "");
      return { from: start, to: end, put, selFrom: start + put.length, selTo: start + put.length, last: null };
    }
    if (command.lines) {
      const start = lineStart(text, from), end = lineEnd(text, to > from && text[to - 1] === "\n" ? to - 1 : to), mark = command.lines;
      const lines = text.slice(start, end).split("\n"), full = lines.filter(l => l.trim()), off = full.length > 0 && full.every(l => l.startsWith(mark));
      const put = lines.map(l => off ? (l.startsWith(mark) ? l.slice(mark.length) : l) : (l.trim() || lines.length === 1) && !l.startsWith(mark) ? mark + l : l).join("\n");
      const caret = Math.max(start, from + put.length - (end - start));
      return { from: start, to: end, put, selFrom: from === to ? caret : start, selTo: from === to ? caret : start + put.length, last: null };
    }
    if (last && text.startsWith(last.put, last.from) && from >= last.from && to <= last.from + last.put.length)
      return { from: last.from, to: last.from + last.put.length, put: last.was, selFrom: last.from + last.selFrom, selTo: last.from + last.selTo, last: null };
    const at = command.text.indexOf("¦"), pre = command.text.slice(0, at), post = command.text.slice(at + 1);
    if (command.wraps) {
      let around = from >= pre.length && text.slice(from - pre.length, from) === pre && text.startsWith(post, to);
      if (/^\*+$/.test(pre)) {                          // stars: **x** is bold, *x* italic, ***x*** both, so the run of stars around the selection decides
        let l = 0, r = 0; while (text[from - 1 - l] === "*") l++; while (text[to + r] === "*") r++;
        const run = Math.min(l, r); around = pre.length === 2 ? run >= 2 : run % 2 === 1;
      }
      if (around) return { from: from - pre.length, to: to + post.length, put: chosen, selFrom: from - pre.length, selTo: to - pre.length, last: null };
      if (chosen.length >= pre.length + post.length && chosen.startsWith(pre) && chosen.endsWith(post)) {      // the marks are selected too
        const inner = chosen.slice(pre.length, chosen.length - post.length); return { from, to, put: inner, selFrom: from, selTo: from + inner.length, last: null };
      }
    }
    const takes = command.wraps || command.text.includes("§"), start = takes ? from : to;               // one that has no place for the selected text goes after it
    const [above, below] = command.block ? room(text, start, to) : ["", ""], tail = post.replace("§", () => chosen);
    const put = above + pre + (command.wraps ? chosen : "") + tail + below, caret = start + above.length + pre.length;
    return { from: start, to, put, selFrom: caret, selTo: caret + (command.wraps ? chosen.length : 0),
             last: { from: start, put, was: takes ? chosen : "", selFrom: 0, selTo: takes ? chosen.length : 0 } };
  }
  root.AppInsert = { edit };
})(typeof window === "undefined" ? globalThis : window);
