// A FILE THAT ANOTHER PROGRAM CHANGED: three texts, line by line. Pure functions, no page.
//   base   the text as it was last loaded or saved      mine   the text in the window      disk   the text in the file now
// Lines that only the file has changed are taken and marked, lines that only the window has changed stay, and where both changed the same lines the window's stay and the file's are
// kept with the mark. The Mac editor does the same (gui/mac/Sources/Editor/Merge.swift); tests/fixtures/merge-cases.json holds the cases both run.
(function (root) {
  "use strict";
  const TABLE = 4e6;      // the largest table of lines against lines for a stretch without a line that occurs once; a larger one counts as changed as a whole. For speed only.

  // The lines without their ends (`key`), where each starts, how long its end is, and the line end most have (null = there is only one line).
  function read(text) {
    const key = text.split(/\r\n|\r|\n/), last = key.length - 1, starts = [], ends = []; let at = 0, windows = 0, old = 0;
    for (let i = 0; i <= last; i++) {
      starts.push(at); at += key[i].length;
      const n = i === last ? 0 : text[at] === "\r" && text[at + 1] === "\n" ? 2 : 1; if (n === 2) windows++; else if (n && text[at] === "\r") old++;
      ends.push(n); at += n;
    }
    return { text, key, starts, ends, end: !last ? null : windows * 2 > last ? "\r\n" : old * 2 > last ? "\r" : "\n" };
  }

  // Stretches of equal lines [i, j, n] of a and b, rising: what is equal at both ends, then the lines that occur once on either side in their longest rising order, and so on between them.
  function same(a, b) {
    const out = [];
    const add = (i, j, n) => { const l = out[out.length - 1]; if (l && l[0] + l[2] === i && l[1] + l[2] === j) l[2] += n; else if (n) out.push([i, j, n]); };
    function once(a0, a1, b0, b1) {
      const seen = new Map();
      for (let i = a0; i < a1; i++) { const s = seen.get(a[i]); if (s) s[0]++; else seen.set(a[i], [1, i, 0, 0]); }
      for (let j = b0; j < b1; j++) { const s = seen.get(b[j]); if (s) { s[2]++; s[3] = j; } }
      const pairs = [...seen.values()].filter(s => s[0] === 1 && s[2] === 1).map(s => [s[1], s[3]]);      // in the order of a
      const tops = [], before = [];
      pairs.forEach((p, n) => {
        let lo = 0, hi = tops.length; while (lo < hi) { const m = (lo + hi) >> 1; if (pairs[tops[m]][1] < p[1]) lo = m + 1; else hi = m; }
        before[n] = lo ? tops[lo - 1] : -1; tops[lo] = n;
      });
      const line = []; for (let n = tops.length ? tops[tops.length - 1] : -1; n >= 0; n = before[n]) line.push(pairs[n]);
      return line.reverse();
    }
    function table(a0, a1, b0, b1) {
      const w = b1 - b0 + 1, t = new Int32Array((a1 - a0 + 1) * w);
      for (let i = a1 - a0 - 1; i >= 0; i--) for (let j = b1 - b0 - 1; j >= 0; j--)
        t[i * w + j] = a[a0 + i] === b[b0 + j] ? t[(i + 1) * w + j + 1] + 1 : Math.max(t[(i + 1) * w + j], t[i * w + j + 1]);
      for (let i = 0, j = 0; i < a1 - a0 && j < b1 - b0;) {
        if (a[a0 + i] === b[b0 + j]) { add(a0 + i, b0 + j, 1); i++; j++; } else if (t[(i + 1) * w + j] >= t[i * w + j + 1]) i++; else j++;
      }
    }
    function go(a0, a1, b0, b1) {
      let n = 0; while (a0 + n < a1 && b0 + n < b1 && a[a0 + n] === b[b0 + n]) n++;
      add(a0, b0, n); a0 += n; b0 += n;
      let m = 0; while (a1 - m > a0 && b1 - m > b0 && a[a1 - m - 1] === b[b1 - m - 1]) m++;
      a1 -= m; b1 -= m;
      if (a0 < a1 && b0 < b1) {
        const anchors = once(a0, a1, b0, b1);
        if (anchors.length) { let x = a0, y = b0; for (const [i, j] of anchors) { go(x, i, y, j); add(i, j, 1); x = i + 1; y = j + 1; } go(x, a1, y, b1); }
        else if ((a1 - a0) * (b1 - b0) <= TABLE) table(a0, a1, b0, b1);
      }
      add(a1, b1, m);
    }
    go(0, a.length, 0, b.length);
    return out;
  }
  // What lies between them: lines from..to of the one stand for lines at..end of the other.
  function gaps(runs, a, b) {
    const out = []; let i = 0, j = 0;
    for (const [x, y, n] of [...runs, [a.length, b.length, 0]]) { if (x > i || y > j) out.push({ from: i, to: x, at: j, end: y }); i = x + n; j = y + n; }
    return out;
  }
  const equal = (a, b) => a.length === b.length && a.every((l, i) => l === b[i]);
  // Two changes of the same lines. New lines at the edge of changed ones are not: they stand before or after them.
  const meet = (h, g) => h.from === h.to && g.from === g.to ? h.from === g.from
    : h.from === h.to ? g.from < h.from && h.from < g.to : g.from === g.to ? h.from < g.from && g.from < h.to : Math.max(h.from, g.from) < Math.min(h.to, g.to);

  // `marks` = the marks that are still in the window, with their lines in `mine`: several saves in a row are one change in each place, and one that is taken back leaves no mark.
  // Answers {text, edits, marks, share}:
  //   edits  {from, to, put} in characters of `mine`, rising: they make `text` of it, and what they do not touch keeps its place
  //   marks  {kind, from, to, old, theirs}, lines from..to (without `to`) of `text`; kind "taken": `old` is what stood there; "both": the window's lines stand there, `theirs` are the file's
  //   share  how much of the file is new, in per cent of its lines
  function merge(base, mine, disk, marks = []) {
    const B = read(base), M = read(mine), D = read(disk), end = (D.end && D.end !== B.end ? D.end : M.end || D.end || B.end) || "\n";
    const kept = same(B.key, D.key), theirs = gaps(kept, B.key, D.key).map(h => ({ ...h, theirs: true })), ours = waiting(mine === base ? [] : gaps(same(B.key, M.key), B.key, M.key), marks);
    const most = Math.max(B.key.length, D.key.length), share = Math.floor(100 * (most - kept.reduce((n, r) => n + r[2], 0)) / most);
    // changes that meet are one group; a group stands for lines from..to of the base, and of `mine` and `disk`
    const groups = [];
    for (const h of [...ours, ...theirs].sort((x, y) => x.from - y.from || x.to - y.to)) {
      const g = groups[groups.length - 1];
      if (g && g.some(x => !x.theirs !== !h.theirs && meet(x, h))) g.push(h); else groups.push([h]);
    }
    let moved = 0, ahead = 0;                         // how far `mine` is ahead of the base before this group, and the new text of `mine`
    const taken = [], both = [];
    for (const g of groups) {
      const from = Math.min(...g.map(h => h.from)), to = Math.max(...g.map(h => h.to)), side = t => g.filter(h => !h.theirs === !t), mineHas = side(false), diskHas = side(true);
      const at = from + moved; moved += mineHas.reduce((n, h) => n + (h.end - h.at) - (h.to - h.from), 0);
      const until = to + moved;
      if (!diskHas.length) { for (const h of mineHas) for (const m of h.marks || []) both.push({ ...m, ahead, was: m }); continue; }
      const first = diskHas[0], last = diskHas[diskHas.length - 1], lines = D.key.slice(first.at - (first.from - from), last.end + (to - last.to));
      if (!mineHas.length) { taken.push({ from: at, to: until, put: lines }); ahead += lines.length - (to - from); }
      else if (!equal(M.key.slice(at, until), lines)) both.push({ kind: "both", from: at, to: until, old: B.key.slice(from, to), theirs: lines, ahead });
    }
    const lines = swap(M.key, taken); if (!lines.length) lines.push("");
    return { ...write(M, D, end, taken, lines, mine === base && !both.length), marks: join(M, lines, both, marks), share };
  }

  // A place that waits for the user's answer counts as changed in the window, also when its lines were saved since: what the program writes there next is not taken without a word.
  function waiting(ours, marks) {
    for (const m of marks) if (m.kind === "both") {
      const near = ours.filter(h => h.at <= m.to && m.from <= h.end), before = ours.filter(h => h.end < m.from).pop(), first = near[0], last = near[near.length - 1];
      const at = Math.min(m.from, ...near.map(h => h.at)), end = Math.max(m.to, ...near.map(h => h.end)), off = first ? first.at - first.from : before ? before.end - before.to : 0;
      const place = { from: at - off, to: end - (last ? last.end - last.to : off), at, end, marks: [...near.flatMap(h => h.marks || []), m] };
      ours = [...ours.filter(h => !near.includes(h)), place].sort((x, y) => x.at - y.at || x.end - y.end);
    }
    return ours;
  }

  // The lines with others in the places of `list`.
  function swap(lines, list) {
    const all = []; let at = 0; const copy = to => { for (; at < to; at++) all.push(lines[at]); };
    for (const i of list) { copy(i.from); for (const l of i.put) all.push(l); at = i.to; }
    copy(lines.length); return all;
  }

  // The new text and the edits that lead to it. The window's own line ends stay, unless the program changed those of the whole file.
  function write(M, D, end, taken, lines, untouched) {
    const count = M.key.length, size = M.text.length, edits = [], places = [];
    for (const n of taken) {                          // two that touch (the window took out what stood between them) are one edit: at the end of the text they would both take the same line break
      const p = places[places.length - 1];
      if (p && p.to === n.from) { p.to = n.to; p.put = p.put.concat(n.put); } else places.push({ ...n });
    }
    for (const n of places) {
      if (n.to < count) edits.push({ from: M.starts[n.from], to: M.starts[n.to], put: n.put.map(l => l + end).join("") });
      else if (!n.from) edits.push({ from: 0, to: size, put: n.put.join(end) });
      else edits.push({ from: n.from < count ? M.starts[n.from] - M.ends[n.from - 1] : size, to: size, put: n.put.map(l => end + l).join("") });
    }
    const parts = []; let at = 0; for (const e of edits) { parts.push(M.text.slice(at, e.from), e.put); at = e.to; }
    const text = parts.join("") + M.text.slice(at);
    // the program changed the line ends of the whole file, or a \r and a \n that came together would read as one
    const whole = untouched ? D.text : M.end && end !== M.end || !equal(read(text).key, lines) ? lines.join(end) : text;
    return whole === text ? { text, edits } : { text: whole, edits: [{ from: 0, to: size, put: whole }] };
  }

  // The marks of the new text. What the program changed is the difference to the window's text as it would be without the program's changes (the old marks put back), so a change that
  // was taken back is none. The places that both changed divide the text: no taken lines reach across one.
  function join(M, lines, both, marks) {
    const fresh = both.filter(b => !b.was), stay = marks.map(m => m.kind === "both" ? both.find(b => b.was === m) : fresh.some(b => meet(m, b)) ? null : m).filter(Boolean);
    const out = []; let old = [], at = 0, start = 0;
    const copy = to => { for (; at < to; at++) old.push(M.key[at]); };
    const taken = until => { const now = lines.slice(start, until); for (const h of gaps(same(old, now), old, now)) out.push({ kind: "taken", from: start + h.at, to: start + h.end, old: old.slice(h.from, h.to) }); };
    for (const i of [...stay, ...fresh].sort((x, y) => x.from - y.from || x.to - y.to)) {
      copy(i.from); at = i.to;
      if (i.kind === "taken") { for (const l of i.old) old.push(l); continue; }
      taken(i.from + i.ahead); out.push({ kind: "both", from: i.from + i.ahead, to: i.to + i.ahead, old: i.old, theirs: i.theirs });
      old = []; start = i.to + i.ahead;
    }
    copy(M.key.length); taken(lines.length);
    return out;
  }
  root.AppMerge = { merge };
})(typeof window === "undefined" ? globalThis : window);
