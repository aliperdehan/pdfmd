// MARKS IN A PDF, as numbers: which rectangles make a marked line, what the eraser touches, and what pdf.js is given to write. Everything is in the
// PDF's own units (points, y upwards). Pure functions, no page. A mark is {page, kind, color, opacity, width, quads: [[x0, y0, x1, y1]]} for a
// highlight that follows the letters, or {…, strokes: [[[x, y], …]]} for what was drawn; `file` is its name in the PDF when it was there before.
(function (root) {
  "use strict";
  const INK = 15, HIGHLIGHT = 9, ROUND = 0.5522847;      // pdf.js's names for the two kinds; the usual number for a quarter circle drawn as a curve
  const box = points => points.reduce((b, [x, y]) => [Math.min(b[0], x), Math.min(b[1], y), Math.max(b[2], x), Math.max(b[3], y)], [Infinity, Infinity, -Infinity, -Infinity]);
  // The rectangles of a selection, one for each piece of text, joined to one for each line. Two columns beside each other stay apart.
  function lines(rects) {
    const out = [];
    for (const r of rects) {
      const h = r[3] - r[1]; if (h <= 0 || r[2] - r[0] <= 0) continue;
      const with_ = out.find(o => { const both = Math.min(o[3], r[3]) - Math.max(o[1], r[1]), low = Math.min(o[3] - o[1], h); return both > low / 2 && r[0] - o[2] < 1.5 * Math.max(h, o[3] - o[1]) && o[0] - r[2] < 1.5 * Math.max(h, o[3] - o[1]); });
      if (with_) { with_[0] = Math.min(with_[0], r[0]); with_[1] = Math.min(with_[1], r[1]); with_[2] = Math.max(with_[2], r[2]); with_[3] = Math.max(with_[3], r[3]); } else out.push([...r]);
    }
    return out;
  }
  // ---- how near the eraser's way comes ----
  const off = (p, a, b) => { const dx = b[0] - a[0], dy = b[1] - a[1], l = dx * dx + dy * dy, t = l ? Math.max(0, Math.min(1, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / l)) : 0; return Math.hypot(p[0] - a[0] - t * dx, p[1] - a[1] - t * dy); };
  const side = (a, b, c) => Math.sign((b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0]));
  const cross = (a, b, c, d) => side(a, b, c) * side(a, b, d) < 0 && side(c, d, a) * side(c, d, b) < 0;
  const between = (a, b, c, d) => (cross(a, b, c, d) ? 0 : Math.min(off(a, c, d), off(b, c, d), off(c, a, b), off(d, a, b)));
  // Whether a disc of radius `r` that goes from a to b touches the mark: the whole way counts, so a fast drag misses nothing.
  function touches(mark, a, b, r) {
    for (const [x0, y0, x1, y1] of mark.quads || []) {
      if (a[0] >= x0 && a[0] <= x1 && a[1] >= y0 && a[1] <= y1) return true;
      const c = [[x0, y0], [x1, y0], [x1, y1], [x0, y1]];
      if (c.some((p, i) => between(a, b, p, c[(i + 1) % 4]) <= r)) return true;
    }
    const reach = r + (mark.width || 0) / 2;
    return (mark.strokes || []).some(s => (s.length === 1 ? off(s[0], a, b) <= reach : s.some((p, i) => i && between(a, b, s[i - 1], p) <= reach)));
  }
  // ---- a drawn line ----
  // Fewer points: those that lie within `most` of the line between their neighbours are left out (Douglas and Peucker).
  function thin(points, most) {
    if (points.length < 3) return points;
    const keep = new Set([0, points.length - 1]), todo = [[0, points.length - 1]];
    while (todo.length) {
      const [i, j] = todo.pop(); let far = most, at = -1;
      for (let k = i + 1; k < j; k++) { const d = off(points[k], points[i], points[j]); if (d > far) { far = d; at = k; } }
      if (at > 0) { keep.add(at); todo.push([i, at], [at, j]); }
    }
    return points.filter((_, k) => keep.has(k));
  }
  // The curve through the points: [[c1x, c1y, c2x, c2y, x, y], …] after the first one.
  function curve(p) {
    return p.slice(1).map((q, i) => { const a = p[i], z = p[i - 1] || a, n = p[i + 2] || q; return [a[0] + (q[0] - z[0]) / 6, a[1] + (q[1] - z[1]) / 6, q[0] - (n[0] - a[0]) / 6, q[1] - (n[1] - a[1]) / 6, q[0], q[1]]; });
  }
  // The outline of a broad line with round ends, as one path: a capsule for each piece, all of them drawn anticlockwise, so that where they overlap
  // nothing gets darker and no hole appears; the way from one to the next is gone back at the end and so encloses nothing.
  function ribbon(points, width) {
    const r = width / 2, k = r * ROUND, out = [], starts = [], none = [NaN, NaN, NaN, NaN];
    const pairs = points.length === 1 ? [[points[0], points[0]]] : points.slice(1).map((q, i) => [points[i], q]);
    for (const [p, q] of pairs) {
      const l = Math.hypot(q[0] - p[0], q[1] - p[1]), u = l ? [(q[0] - p[0]) / l, (q[1] - p[1]) / l] : [1, 0], v = [-u[1], u[0]];
      const at = (c, a, b) => [c[0] + u[0] * a + v[0] * b, c[1] + u[1] * a + v[1] * b], to = (...c) => out.push(...c.flat());
      const s = at(p, 0, -r); starts.push(s); to(none, s);
      to(none, at(q, 0, -r)); to(at(q, k, -r), at(q, r, -k), at(q, r, 0)); to(at(q, r, k), at(q, k, r), at(q, 0, r));
      to(none, at(p, 0, r)); to(at(p, -k, r), at(p, -r, k), at(p, -r, 0)); to(at(p, -r, -k), at(p, -k, -r), s);
    }
    for (const s of starts.slice(0, -1).reverse()) out.push(...none, ...s);
    return out;
  }
  // ---- to pdf.js and back ----
  const rgb = color => [1, 3, 5].map(i => parseInt(color.slice(i, i + 2), 16));
  function toSaved(mark) {
    const base = { pageIndex: mark.page, rotation: 0, color: rgb(mark.color), opacity: mark.opacity };
    if (mark.quads) {
      const b = mark.quads.reduce((a, q) => [Math.min(a[0], q[0]), Math.min(a[1], q[1]), Math.max(a[2], q[2]), Math.max(a[3], q[3])], [Infinity, Infinity, -Infinity, -Infinity]);
      return { ...base, annotationType: HIGHLIGHT, rect: b, quadPoints: mark.quads.flatMap(([x0, y0, x1, y1]) => [x0, y1, x1, y1, x0, y0, x1, y0]), outlines: mark.quads.map(([x0, y0, x1, y1]) => [x0, y0, x0, y1, x1, y1, x1, y0]) };
    }
    const [p] = mark.strokes, half = mark.width / 2 + 1, b = box(p), rect = [b[0] - half, b[1] - half, b[2] + half, b[3] + half], points = [p.flat()];
    if (mark.kind === "marker") return { ...base, annotationType: INK, rect, thickness: mark.width, outlines: { outline: ribbon(p, mark.width), points } };
    return { ...base, annotationType: INK, rect, thickness: mark.width, paths: { lines: [[NaN, NaN, NaN, NaN, ...p[0], ...curve(p).flat()]], points } };
  }
  // A mark that the PDF had already, whoever made it: enough to touch and to take away. Null for what is no mark (a link, a form's field).
  function fromFile(a, page) {
    const mark = { page, file: a.id, popup: a.popupRef || "" }, q = a.quadPoints;
    if (/^(Highlight|Underline|StrikeOut|Squiggly)$/.test(a.subtype)) {
      mark.quads = q && q.length ? Array.from({ length: q.length / 8 }, (_, i) => box([0, 2, 4, 6].map(k => [q[8 * i + k], q[8 * i + k + 1]]))) : [[...a.rect]];
      return mark;
    }
    if (a.subtype === "Ink") {
      // the number in the file; pdf.js puts 1 into `width` for a line wider than half of its rectangle, as every level or upright one is
      mark.width = a.borderStyle?.rawWidth || a.borderStyle?.width || 1;
      mark.strokes = (a.inkLists || []).map(l => Array.from({ length: l.length / 2 }, (_, i) => [l[2 * i], l[2 * i + 1]])).filter(s => s.length);
      if (!mark.strokes.length) return null;
      // One line in one colour with no comment can be written anew somewhere else and is still the same; anything else stays where it is.
      if (mark.strokes.length === 1 && a.color && !mark.popup && !a.contentsObj?.str) { mark.opacity = a.opacity ?? 1; mark.color = "#" + [...a.color].map(v => v.toString(16).padStart(2, "0")).join(""); mark.kind = mark.opacity < 1 ? "marker" : "pen"; }
      return mark;
    }
    return a.subtype === "FreeText" ? { ...mark, quads: [[...a.rect]] } : null;
  }
  // ---- a mark that is moved ----
  const bounds = mark => { const half = mark.quads ? 0 : (mark.width || 0) / 2, b = box(mark.quads ? mark.quads.flatMap(q => [[q[0], q[1]], [q[2], q[3]]]) : mark.strokes.flat()); return [b[0] - half, b[1] - half, b[2] + half, b[3] + half]; };
  // Only what was drawn: a highlight belongs to its letters.
  const movable = mark => !!mark.strokes && mark.strokes.length === 1 && !!mark.color;
  // The same mark elsewhere, a new one: by `by`, but not over the edge of `page` ([x0, y0, x1, y1]) further than it was already.
  function moved(mark, by, page) {
    const b = bounds(mark), [dx, dy] = [0, 1].map(i => Math.max(Math.min(0, page[i] - b[i]), Math.min(Math.max(0, page[i + 2] - b[i + 2]), by[i])));
    return { page: mark.page, kind: mark.kind, color: mark.color, opacity: mark.opacity, width: mark.width, strokes: mark.strokes.map(s => s.map(([x, y]) => [x + dx, y + dy])) };
  }
  root.AppMarks = { bounds, movable, moved, lines, touches, thin, curve, ribbon, toSaved, fromFile };
})(typeof window === "undefined" ? globalThis : window);
