// MARKDOWN of the preview at the space bar: Pandoc's Markdown as far as a small window needs it, without pdfmd or Pandoc, which cannot run there. What it cannot show
// (a grid table, a picture, TeX, a block that pdfmd fills in) is named and stands as it was written. Nothing of the document reaches the page as HTML: every character is
// escaped, and only the tags written here come out. Strings in, strings out; no page.
//   render(text, {breaks, math(tex, display) -> html | null, code(text, language) -> html, tabWidth}) -> html
(function (root, factory) {
  if (typeof module === "object" && module.exports) module.exports = factory();
  else root.PreviewMarkdown = factory();
})(typeof window === "undefined" ? globalThis : window, function () {
  "use strict";
  const esc = s => s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
  const PLAIN_TAGS = new Set("b i u s em strong mark small sub sup del ins kbd code var samp q cite abbr br wbr".split(" "));
  const ENTITIES = { nbsp: "\u00a0", amp: "&", lt: "<", gt: ">", quot: "\"", copy: "©", mdash: "—", ndash: "–", hellip: "…", deg: "°", times: "×", micro: "µ", middot: "·", rarr: "→", larr: "←", shy: "\u00ad" };
  const MATH_BLOCK = /^\\begin\{(equation|align|gather|multline|eqnarray|alignat)(\*?)\}/;

  function render(text, options = {}) {
    const math = options.math || (() => null), paint = options.code || esc, tab = options.tabWidth || 4;
    const notes = new Map(), used = [], links = new Map();
    let depth = 0;

    // ---- inside a line -------------------------------------------------------------------------------------------------------------------------------------------
    const asWritten = (t, kind) => `<code class="asis" title="${esc(kind)}">${esc(t)}</code>`;
    const formula = (tex, display, whole) => { const m = math(tex, display); return m === null ? (display ? unshown("Formula", tex.trim()) : asWritten(whole, "formula")) : display ? `<div class="math">${m}</div>` : m; };

    /** Where each "[" of a line of text ends (the offset after its "]"), found in one pass; escaped ones and those in code do not count. */
    function brackets(s) {
      const ends = new Map(), open = [], runs = new Map();          // `runs`: a run of backticks that has no partner is not looked for again
      for (let i = 0; i < s.length; i++) {
        if (s[i] === "\\") i++;
        else if (s[i] === "`") { const run = /^`+/.exec(s.slice(i, i + 200))[0], end = runs.get(run) === false ? -1 : s.indexOf(run, i + run.length); if (end > 0) i = end + run.length - 1; else { runs.set(run, false); i += run.length - 1; } }
        else if (s[i] === "[") open.push(i);
        else if (s[i] === "]" && open.length) ends.set(open.pop(), i + 1);
      }
      return ends;
    }
    const trimmed = t => { let e = t.length; while (e && (t[e - 1] === " " || t[e - 1] === "\t")) e--; return t.slice(0, e); };      // not a regular expression: a million blanks would take it for ever
    const attributes = s => (/^\{[^{}\n]*\}/.exec(s) || [""])[0];
    const name = target => { try { return decodeURIComponent(target); } catch { return target; } };
    const picture = (alt, target) => `<span class="picture"><b>Picture</b> ${esc(name(target))}${alt ? `<br>${inline(alt)}` : ""}</span>`;
    const link = (label, target) => `<a title="${esc(name(target))}">${label}</a>`;

    let within = 0;
    function inline(s) {
      if (within > 50) return esc(s);
      within++; try { return line(s); } finally { within--; }
    }
    function line(s) {
      const ends = brackets(s), bracket = at => ends.get(at) || -1;
      const out = [], marks = [];                                   // `marks`: the runs of * and _ that may open or close something
      let words = "", from = 0, to = 0;                             // plain text not written yet, and where it stands
      const add = (t, at) => { if (!words) from = at; words += t; to = at + t.length; };
      const beside = (at, step) => { while (s[at] === "*" || s[at] === "_") at += step; const c = s[at] || " "; return /[-.]/.test(c) ? "x" : c; };      // which way a quote curls depends on it
      const flush = () => { if (words) { out.push(esc(smart(beside(from - 1, -1) + words + beside(to, 1)).slice(1, -1))); words = ""; } };
      const push = html => { flush(); out.push(html); };
      const smart = t => t.replace(/---/g, "—").replace(/--/g, "–").replace(/\.\.\./g, "…").replace(/(^|[\s([{\/—–\u00a0])"(?=\S)/g, "$1“").replace(/"/g, "”").replace(/(^|[\s([{—–“\u00a0])'(?=\S)/g, "$1‘").replace(/'/g, "’");
      for (let i = 0; i < s.length;) {
        const c = s[i], rest = s.slice(i); let m;
        if (c === "\\") {
          if (s[i + 1] === "\n") { push("<br>"); i += 2; continue; }
          if ((m = /^\\\(([^]+?)\\\)/.exec(rest))) { push(formula(m[1], false, m[0])); i += m[0].length; continue; }
          if (s[i + 1] === " ") { add("\u00a0", i); i += 2; continue; }
          if (/^\\[!-\/:-@[-`{-~]/.test(rest)) { flush(); out.push(esc(s[i + 1])); i += 2; continue; }
          if ((m = /^\\[A-Za-z]+\*?(?:\[[^\]\n]*\]|\{[^{}\n]*\})*/.exec(rest))) { push(asWritten(m[0], "TeX")); i += m[0].length; continue; }
        }
        if (c === "`") {
          const run = /^`+/.exec(rest)[0]; let end = i + run.length;
          for (;;) { end = s.indexOf(run, end); if (end < 0 || (s[end + run.length] !== "`" && s[end - 1] !== "`")) break; while (s[end] === "`") end++; }
          if (end > 0) { const inside = s.slice(i + run.length, end).replace(/\n/g, " ").trim(); i = end + run.length; const a = attributes(s.slice(i)); i += a.length; push(/^\{=/.test(a) ? asWritten(inside, "raw " + a.slice(2, -1)) : `<code>${esc(inside)}</code>`); continue; }
          add(run, i); i += run.length; continue;
        }
        if (c === "$") {
          if ((m = /^\$\$([^]+?)\$\$/.exec(rest)) && !/\n[ \t]*\n/.test(m[1])) { const a = attributes(s.slice(i + m[0].length).replace(/^ /, "")); push(formula(m[1], true, m[0])); i += m[0].length; if (a) i = s.indexOf(a, i) + a.length; continue; }
          if ((m = /^\$((?:[^$\\\s]|\\[^])|(?:[^$\\\s]|\\[^])(?:[^$\\]|\\[^])*?(?:[^$\\\s]|\\[^]))\$(?![0-9])/.exec(rest))) { push(formula(m[1], false, m[0])); i += m[0].length; continue; }
        }
        if (c === "!" && s[i + 1] === "[") {
          const end = bracket(i + 1);
          if (s[i + 2] === "[" && (m = /^!\[\[([^\[\]\n|]+)(?:\|([^\]\n]*))?\]\]/.exec(rest))) { push(picture("", m[1])); i += m[0].length; continue; }
          if (end > 0) {
            const alt = s.slice(i + 2, end - 1), t = target(s, end), ref = t ? null : reference(s, end, alt);
            if (t || ref) { push(picture(alt, (t || ref).to)); i = (t || ref).end; i += attributes(s.slice(i)).length; continue; }
          }
        }
        if (c === "^" && s[i + 1] === "[") { const end = bracket(i + 1); if (end > 0) { const key = "\u0000" + used.length; notes.set(key, [s.slice(i + 2, end - 1)]); push(note(key)); i = end; continue; } }
        if (c === "[") {
          if ((m = /^\[\^([^\]\s]+)\]/.exec(rest)) && notes.has(m[1])) { push(note(m[1])); i += m[0].length; continue; }
          if ((m = /^\[\[([^\[\]\n|]+)(?:\|([^\]\n]*))?\]\]/.exec(rest))) { push(link(esc(m[2] || m[1]), m[1])); i += m[0].length; continue; }
          const end = bracket(i);
          if (end > 0) {
            const label = s.slice(i + 1, end - 1), t = target(s, end);
            if (t) { push(link(inline(label), t.to)); i = t.end + attributes(s.slice(t.end)).length; continue; }
            if (/(^|[\s;([-])@[A-Za-z0-9_{]/.test(label)) { push(`<span class="cite">[${esc(label)}]</span>`); i = end; continue; }
            const a = attributes(s.slice(end));
            if (a) { push(`<span class="span${/\.(mark|highlight)\b/.test(a) ? " mark" : /\.(smallcaps|sc)\b/.test(a) ? " caps" : /\.(underline|ul)\b/.test(a) ? " under" : ""}" title="${esc(a)}">${inline(label)}</span>`); i = end + a.length; continue; }
            const ref = reference(s, end, label);
            if (ref) { push(link(inline(label), ref.to)); i = ref.end; continue; }
          }
        }
        if (c === "@" && !/[A-Za-z0-9]/.test(s[i - 1] || "") && (m = /^@(?:\{[^}\n]+\}|[A-Za-z0-9_](?:[A-Za-z0-9_]|[:.#$%&+?<>~\/-](?=[A-Za-z0-9_]))*)/.exec(rest))) { push(`<span class="cite">${esc(m[0])}</span>`); i += m[0].length; continue; }
        if (c === "<") {
          if ((m = /^<!--[^]*?-->/.exec(rest))) { i += m[0].length; continue; }
          if ((m = /^<((?:https?|mailto|ftp):[^\s<>]+|[^\s<>@]+@[^\s<>@]+)>/.exec(rest))) { push(link(esc(m[1]), m[1])); i += m[0].length; continue; }
          if ((m = /^<(\/?)([A-Za-z][A-Za-z0-9]*)(?:\s[^<>]*)?\/?>/.exec(rest))) { const tag = m[2].toLowerCase(); i += m[0].length; if (PLAIN_TAGS.has(tag)) { flush(); out.push({ tag, end: !!m[1] }); } continue; }
        }
        if (c === "&" && (m = /^&(?:#([0-9]{1,7})|#x([0-9a-f]{1,6})|([a-z]+));/i.exec(rest))) {
          const code = m[1] ? +m[1] : m[2] ? parseInt(m[2], 16) : 0, char = m[3] ? ENTITIES[m[3]] : code > 0 && code < 0x110000 ? String.fromCodePoint(code) : "";
          if (char) { flush(); out.push(esc(char)); i += m[0].length; continue; }
        }
        if (c === "{" && (m = /^\{(?:=|ans\b)[^{}\n]*\}/.exec(rest))) { push(asWritten(m[0], "calculator")); i += m[0].length; continue; }
        if (c === "=" && (m = /^==(?=\S)([^\n]+?\S)==|^==(\S)==/.exec(rest))) { push(`<mark>${inline(m[1] || m[2])}</mark>`); i += m[0].length; continue; }
        if (c === "~" && (m = /^~~(?=\S)([^]+?)~~/.exec(rest))) { push(`<del>${inline(m[1])}</del>`); i += m[0].length; continue; }
        if (c === "~" && (m = /^~((?:[^~\s\\]|\\[^])+)~/.exec(rest))) { push(`<sub>${inline(m[1])}</sub>`); i += m[0].length; continue; }
        if (c === "^" && (m = /^\^((?:[^^\s\\]|\\[^])+)\^/.exec(rest))) { push(`<sup>${inline(m[1])}</sup>`); i += m[0].length; continue; }
        if (c === "*" || c === "_") {
          const run = (c === "*" ? /^\*+/ : /^_+/).exec(rest)[0], before = s[i - 1] || " ", after = s[i + run.length] || " ", letter = /[\p{L}\p{N}]/u;
          const opens = !/\s/.test(after) && (c === "*" || !letter.test(before)), closes = !/\s/.test(before) && (c === "*" || !letter.test(after));
          flush(); marks.push({ at: out.length, c, n: run.length, all: run.length, opens, closes, before: [], after: [] }); out.push(""); i += run.length; continue;
        }
        if (c === "\n") { const hard = words.endsWith("  "); words = trimmed(words); if (hard || options.breaks) push("<br>\n"); else add("\n", i); i++; continue; }
        const run = /^[^\\`$!^\[@<&=~*_{\n]+/.exec(rest); add(run ? run[0] : c, i); i += run ? run[0].length : 1;
      }
      flush(); pair(marks); for (const k of marks) out[k.at] = [...k.after, k.c.repeat(k.n), ...k.before];
      return balance(out.flat());
    }
    /** Emphasis: each run that may close looks back for the nearest one that may open it; what stands between them and found no partner stays as written. */
    function pair(marks) {
      const floor = {};                                             // below this mark no partner was found for one of this kind
      for (let i = 0; i < marks.length; i++) {
        const close = marks[i]; if (!close.closes) continue;
        const kind = close.c + close.all % 3 + close.opens, least = floor[kind] || 0; floor[kind] = i;
        for (let j = i - 1; j >= least && close.n; j--) {
          const open = marks[j]; if (!open.opens || !open.n || open.c !== close.c) continue;
          if ((open.closes || close.opens) && (open.all + close.all) % 3 === 0 && (open.all % 3 || close.all % 3)) continue;      // CommonMark's rule for **a*b*c**
          while (open.n && close.n) { const two = open.n > 1 && close.n > 1, tag = two ? "strong" : "em"; open.before.unshift({ tag }); close.after.push({ tag, end: true }); open.n -= two ? 2 : 1; close.n -= two ? 2 : 1; }
          for (let k = j + 1; k < i; k++) marks[k].opens = false;
          floor[kind] = least;
        }
      }
    }
    /** Emphasis and the few HTML tags that are kept: each one closed again, and none across another. */
    function balance(out) {
      const open = []; let html = "";
      for (const o of out) {
        if (typeof o === "string") { html += o; continue; }
        if (o.tag === "br" || o.tag === "wbr") { html += `<${o.tag}>`; continue; }
        if (!o.end) { open.push(o.tag); html += `<${o.tag}>`; } else if (open.includes(o.tag)) for (;;) { const t = open.pop(); html += `</${t}>`; if (t === o.tag) break; }
      }
      return html + open.reverse().map(t => `</${t}>`).join("");
    }
    /** `(target "title")` at `at`. */
    function target(s, at) {
      if (s[at] !== "(") return null;
      const m = /^\(\s*(?:<([^<>\n]*)>|((?:[^\s()\\]|\\[^]|\((?:[^()\\]|\\[^])*\))*))(?:\s+(?:"[^"]*"|'[^']*'|\([^()]*\)))?\s*\)/.exec(s.slice(at));
      return m ? { to: m[1] !== undefined ? m[1] : m[2], end: at + m[0].length } : null;
    }
    function reference(s, at, label) {
      const m = /^ ?\[([^\]\n]*)\]/.exec(s.slice(at)), key = ((m && m[1]) || label).toLowerCase().replace(/\s+/g, " ").trim(), to = links.get(key);
      return to === undefined ? null : { to, end: at + (m ? m[0].length : 0) };
    }
    function note(key) { let n = used.indexOf(key) + 1; if (!n) n = used.push(key); return `<sup class="note">${n}</sup>`; }

    // ---- blocks --------------------------------------------------------------------------------------------------------------------------------------------------
    const unshown = (what, source, language = "") => `<figure class="unshown"><figcaption>${esc(what)}, as written</figcaption><pre><code>${paint(source, language)}</code></pre></figure>`;
    const blank = l => /^\s*$/.test(l), indent = l => /^ */.exec(l)[0].length;
    const FENCE = /^ {0,3}(`{3,}|~{3,})\s*([^`]*)$/, HEAD = /^(#{1,6})(?:[ \t]+(.*?))?[ \t]*$/, RULE = /^ {0,3}([*_-])(?:[ \t]*\1){2,}[ \t]*$/, DIV = /^ {0,3}(:{3,})[ \t]*(.*?)[ \t]*:*[ \t]*$/;
    const ITEM = /^( {0,3})([-*+]|(?:#|[0-9]{1,9}|[A-Za-z]|[ivxlcdm]{1,7})[.)]|\((?:#|[0-9]{1,9}|[A-Za-z]|@[A-Za-z0-9_-]*|[ivxlcdm]{1,7})\))([ \t]+|$)/;
    const SEPARATOR = /^ {0,3}\|?[ \t]*:?-+:?[ \t]*(?:[|+][ \t]*:?-+:?[ \t]*)*\|?[ \t]*$/;
    const CAPTION = /^(?:[Tt]able)?:[ \t]+(?=\S)/;
    const starts = l => HEAD.test(l) || FENCE.test(l) || /^ {0,3}:{3,}[ \t]*\S/.test(l) || /^ {0,3}>/.test(l);
    const item = l => { const m = ITEM.exec(l); return m && !RULE.test(l) && !(/^[A-Z]\.$/.test(m[2]) && m[3].length < 2) ? m : null; };

    const begins = l => { const m = item(l); return !!m && /^(?:[-*+]|\(?(?:1|a|A|i|I|#|@[^)]*)[.)])$/.test(m[2]); };      // a list that may follow a line of text: its first item, not a line that happens to start with "(3)"

    function cells(line) {
      const out = [""]; let s = line.trim(); if (s[0] === "|") s = s.slice(1); if (/(^|[^\\])\|$/.test(s)) s = s.slice(0, -1);
      for (let i = 0; i < s.length; i++) {
        if (s[i] === "\\" && i + 1 < s.length) { out[out.length - 1] += s[i] + s[++i]; continue; }
        if (s[i] === "`") { const run = /^`+/.exec(s.slice(i))[0], end = s.indexOf(run, i + run.length); if (end > 0) { out[out.length - 1] += s.slice(i, end + run.length); i = end + run.length - 1; continue; } }
        if (s[i] === "|") out.push(""); else out[out.length - 1] += s[i];
      }
      return out.map(c => c.trim());
    }
    function pipeTable(lines, i, caption) {
      const headless = SEPARATOR.test(lines[i]), sep = cells(lines[headless ? i : i + 1].replace(/\+/g, "|")), rows = []; let j = i + (headless ? 1 : 2);
      while (j < lines.length && !blank(lines[j]) && lines[j].includes("|")) rows.push(cells(lines[j++]));
      const side = sep.map(c => /^:.*:$/.test(c) ? "center" : /:$/.test(c) ? "right" : /^:/.test(c) ? "left" : ""), tr = (r, t) => `<tr>${sep.map((_, k) => `<${t}${side[k] ? ` class="${side[k]}"` : ""}>${inline(r[k] || "")}</${t}>`).join("")}</tr>`;
      let after = j; while (after < lines.length && blank(lines[after])) after++;
      if (!caption && after < lines.length && CAPTION.test(lines[after])) { const c = []; while (after < lines.length && !blank(lines[after])) c.push(lines[after++]); caption = c.join("\n").replace(CAPTION, ""); j = after; }
      const head = headless ? null : cells(lines[i]);
      return { end: j, html: `<div class="wide"><table>${caption ? `<caption>${inline(caption.replace(/\s*\{[^{}]*\}\s*$/, ""))}</caption>` : ""}${head && head.some(Boolean) ? `<thead>${tr(head, "th")}</thead>` : ""}<tbody>${rows.map(r => tr(r, "td")).join("")}</tbody></table></div>` };
    }
    const isPipe = (lines, i) => lines[i].includes("|") && ((i + 1 < lines.length && SEPARATOR.test(lines[i + 1]) && lines[i + 1].includes("-") && /[|+]/.test(lines[i + 1])) || (SEPARATOR.test(lines[i]) && i + 1 < lines.length && lines[i + 1].includes("|")));

    /** A list from line `i`: its items take what is indented as far as their text. */
    function list(lines, i) {
      const first = item(lines[i]), kind = m => /[-*+]/.test(m[2]) ? m[2] : m[2].replace(/[^.()]+/, "1"), numbered = !/^[-*+]$/.test(first[2]), items = []; let loose = false, j = i;
      while (j < lines.length) {
        const m = item(lines[j]); if (!m || kind(m) !== kind(first)) break;
        const wide = m[0].length, own = [lines[j].slice(wide)], width = m[3].length > 4 ? m[1].length + m[2].length + 1 : wide; let k = j + 1, gap = false;
        for (; k < lines.length; k++) {
          const l = lines[k];
          if (blank(l)) { gap = true; own.push(""); continue; }
          if (indent(l) >= Math.min(width, 4) && indent(l) > m[1].length) { if (gap && indent(l) < width + 4) loose = loose || !item(l.slice(Math.min(indent(l), width))); own.push(l.slice(Math.min(indent(l), width))); gap = false; continue; }
          if (gap || item(l) || starts(l)) break;
          own.push(l);
        }
        const trailing = own.length && blank(own[own.length - 1]);
        while (own.length > 1 && blank(own[own.length - 1])) own.pop();
        items.push(own); j = k;
        const next = j < lines.length && item(lines[j]); if (trailing && next && kind(next) === kind(first)) loose = true;
      }
      const start = numbered && /[0-9]+/.exec(first[2]), letter = numbered && /[A-Za-z]/.exec(first[2]), roman = /^\(?[ivx]+[.)]$/.test(first[2]), type = !letter || /@/.test(first[2]) ? "" : roman ? "i" : /[a-z]/.test(letter[0]) ? "a" : "A";
      const html = items.map(own => {
        const task = /^\[([ xX])\][ \t]+/.exec(own[0]); if (task) own = [own[0].slice(task[0].length), ...own.slice(1)];
        const box = task ? `<span class="box${task[1] === " " ? "" : " done"}"></span>` : "", body = blocks(own, !loose);
        return `<li${task ? ' class="task"' : ""}>${box && /^<p>/.test(body) ? body.replace("<p>", "<p>" + box) : box + body}</li>`;
      }).join("");
      return { end: j, html: numbered ? `<ol${type ? ` type="${type}"` : ""}${start && +start[0] !== 1 ? ` start="${+start[0]}"` : ""}>${html}</ol>` : `<ul>${html}</ul>` };
    }

    const FILLED = /\.(csv|tsv|toc|bibliography|include|excerpt|calc|smiles|molecule|chart)\b/;
    function div(lines, i, m) {
      let j = i + 1, d = 1;
      for (; j < lines.length; j++) { const n = DIV.exec(lines[j]); if (n && n[2]) d++; else if (n && !--d) break; }
      const words = m[2], inside = lines.slice(i + 1, j), title = (/title="([^"]*)"/.exec(words) || [])[1], kind = (/\.([A-Za-z][\w-]*)/.exec(words) || /^([A-Za-z][\w-]*)/.exec(words) || [])[1] || "";
      if (FILLED.test("." + kind)) return { end: Math.min(j + 1, lines.length), html: unshown(`A block pdfmd fills in (${kind})`, lines.slice(i, j + 1).join("\n"), "markdown") };
      const said = kind.replace(/^callout-/, "").replace(/[-_]/g, " ");
      return { end: Math.min(j + 1, lines.length), html: `<section class="div">${said || title ? `<p class="name">${esc(title || said[0].toUpperCase() + said.slice(1))}</p>` : ""}${blocks(inside)}</section>` };
    }

    function blocks(lines, tight = false) {
      if (depth > 40) return `<p>${esc(lines.join("\n"))}</p>`;
      depth++; const out = [];
      for (let i = 0; i < lines.length;) {
        const l = lines[i]; let m;
        if (blank(l)) { i++; continue; }
        if ((m = FENCE.exec(l))) {
          const mark = m[1], pad = indent(l), own = []; let j = i + 1;
          for (; j < lines.length; j++) { const n = /^ {0,3}(`{3,}|~{3,})[ \t]*$/.exec(lines[j]); if (n && n[1][0] === mark[0] && n[1].length >= mark.length) break; own.push(lines[j].slice(Math.min(pad, indent(lines[j])))); }
          const word = m[2].trim(), language = (/^\{?[.=]?([A-Za-z0-9_+-]+)/.exec(word) || ["", ""])[1].toLowerCase(), source = own.join("\n"); i = j + 1;
          out.push(/^\{=/.test(word) ? unshown(`Raw ${language}`, source, language) : /^(mermaid|dot|tikz|smiles)$/.test(language) ? unshown(`A picture made from ${language}`, source) : `<pre${language ? ` title="${esc(language)}"` : ""}><code>${paint(source, language)}</code></pre>`); continue;
        }
        if ((m = HEAD.exec(l)) && (m[2] || l.trim() === m[1])) { const t = (m[2] || "").replace(/[ \t]+#+$/, "").replace(/[ \t]*\{[^{}]*\}$/, ""); out.push(`<h${m[1].length}>${inline(t)}</h${m[1].length}>`); i++; continue; }
        if (indent(l) >= 4) { const own = []; while (i < lines.length && (indent(lines[i]) >= 4 || blank(lines[i]))) own.push(lines[i++].slice(4)); while (own.length && blank(own[own.length - 1])) own.pop(); out.push(`<pre><code>${esc(own.join("\n"))}</code></pre>`); continue; }
        if (i + 1 < lines.length && /^ {0,3}(=+|-+)[ \t]*$/.test(lines[i + 1]) && !item(l) && !starts(l) && !l.includes("|")) { const level = lines[i + 1].includes("=") ? 1 : 2; out.push(`<h${level}>${inline(l.trim().replace(/[ \t]*\{[^{}]*\}$/, ""))}</h${level}>`); i += 2; continue; }
        if (RULE.test(l) && !(/^ {0,3}-+( +-+)+ *$/.test(l))) { out.push("<hr>"); i++; continue; }
        if (/^ {0,3}>/.test(l)) {
          const own = []; while (i < lines.length && !blank(lines[i]) && (/^ {0,3}>/.test(lines[i]) || !starts(lines[i]))) own.push(lines[i++].replace(/^ {0,3}> ?/, ""));
          const call = /^\[!([A-Za-z-]+)\][+-]?[ \t]*(.*)$/.exec(own[0]);
          out.push(call ? `<section class="div"><p class="name">${call[2] ? inline(call[2]) : esc(call[1][0].toUpperCase() + call[1].slice(1).toLowerCase())}</p>${blocks(own.slice(1))}</section>` : `<blockquote>${blocks(own)}</blockquote>`); continue;
        }
        if ((m = DIV.exec(l))) { if (!m[2]) { i++; continue; } const r = div(lines, i, m); out.push(r.html); i = r.end; continue; }
        if (/^ {0,3}<!--/.test(l)) { let j = i; while (j < lines.length && !lines[j].includes("-->")) j++; const after = (lines[j] || "").split("-->").slice(1).join("-->"); i = j + 1; if (after.trim()) out.push(blocks([after.trim()])); continue; }
        if (/^\\newpage\s*$|^\\pagebreak\s*$|^\\clearpage\s*$/.test(l)) { out.push('<hr class="page">'); i++; continue; }
        if ((m = /^\\begin\{([A-Za-z*]+)\}/.exec(l))) {
          let j = i; const end = `\\end{${m[1]}}`; while (j < lines.length && !lines[j].includes(end)) j++;
          if (j < lines.length) { const source = lines.slice(i, j + 1).join("\n"), html = MATH_BLOCK.test(l) ? math(source, true) : null; out.push(html === null ? unshown(MATH_BLOCK.test(l) ? "Formula" : "TeX", source, "tex") : `<div class="math">${html}</div>`); i = j + 1; continue; }
        }
        if (/^ {0,3}\\\[/.test(l)) { let j = i; while (j < lines.length && !blank(lines[j]) && !lines[j].includes("\\]")) j++; if (j < lines.length && lines[j].includes("\\]")) { out.push(formula(lines.slice(i, j + 1).join("\n").replace(/^\s*\\\[/, "").replace(/\\\][^]*$/, ""), true)); i = j + 1; continue; } }
        if (/^ {0,3}\+[-=:+]{2,}\+ *$/.test(l)) { let j = i; while (j < lines.length && /^ {0,3}[+|]/.test(lines[j])) j++; out.push(unshown("A grid table", lines.slice(i, j).join("\n"))); i = j; continue; }
        if (isPipe(lines, i)) { const t = pipeTable(lines, i); out.push(t.html); i = t.end; continue; }
        if (CAPTION.test(l)) { let j = i, k; while (j < lines.length && !blank(lines[j])) j++; k = j; while (k < lines.length && blank(lines[k])) k++; if (k < lines.length && isPipe(lines, k)) { const t = pipeTable(lines, k, lines.slice(i, j).join("\n").replace(CAPTION, "")); out.push(t.html); i = t.end; continue; } }
        if (/^ {0,3}-+(?: +-+)+ *$/.test(l) || (i + 1 < lines.length && /^ {0,3}-+(?: +-+)+ *$/.test(lines[i + 1]) && !item(l))) {
          let j = i + 1; const ruled = /^ {0,3}-+(?: +-+)* *$/; while (j < lines.length && !(blank(lines[j]) && !lines.slice(j + 1, j + 60).some((x, n, a) => ruled.test(x) && !a.slice(0, n).some(y => starts(y))))) j++;
          out.push(unshown("A table drawn with spaces", lines.slice(i, j).join("\n"))); i = j; continue;
        }
        if (/^\| /.test(l)) { const own = []; while (i < lines.length && (/^\|( |$)/.test(lines[i]) || (own.length && /^ +\S/.test(lines[i])))) { if (lines[i][0] === "|") own.push(lines[i].slice(2)); else own[own.length - 1] += " " + lines[i].trim(); i++; } out.push(`<p>${own.map(x => "\u00a0".repeat(indent(x)) + inline(x.trim())).join("<br>")}</p>`); continue; }
        if (item(l)) { const r = list(lines, i); out.push(r.html); i = r.end; continue; }
        // a definition: the term, then lines that start with ":" or "~"
        { let j = i + 1; if (j < lines.length && blank(lines[j])) j++;
          if (j < lines.length && /^ {0,2}[:~][ \t]+\S/.test(lines[j]) && !CAPTION.test(l) && !(isPipe(lines, i))) {
            out.push(`<dl><dt>${inline(l.trim())}</dt>`); i = j;
            while (i < lines.length && /^ {0,2}[:~][ \t]+/.test(lines[i])) { const own = [lines[i].replace(/^ {0,2}[:~][ \t]+/, "")]; for (i++; i < lines.length && ((blank(lines[i]) && i + 1 < lines.length && (indent(lines[i + 1]) >= 4 || /^ {0,2}[:~][ \t]+/.test(lines[i + 1]))) || indent(lines[i]) >= 2 && !/^ {0,2}[:~][ \t]/.test(lines[i]) || (!blank(lines[i]) && !/^ {0,2}[:~][ \t]/.test(lines[i]) && !blank(lines[i - 1]))); i++) own.push(lines[i].replace(/^ {1,4}/, "")); out.push(`<dd>${blocks(own, true)}</dd>`); }
            out.push("</dl>"); continue;
          } }
        const own = [l]; let j = i + 1;
        while (j < lines.length && !blank(lines[j]) && !FENCE.test(lines[j]) && !/^ {0,3}:{3,}/.test(lines[j]) && !(tight && begins(lines[j]))) own.push(lines[j++]);
        // a list may follow its introduction without an empty line, as Obsidian and pdfmd read it
        const at = own.findIndex((x, n) => n > 0 && begins(x) && !/\$\$/.test(own.slice(0, n).join("")));
        if (at > 0) { j = i + at; own.length = at; }
        const text = trimmed(own.map(x => x.trimStart()).join("\n")), html = inline(text); i = j;
        const only = /^<div class="math">[^]*<\/div>$/.test(html) || /^<figure/.test(html) || /^<span class="picture">(?:(?!<span class="picture">)[^])*<\/span>$/.test(html);
        if (html.trim()) out.push(only ? html : tight ? html : /<div class="math">|<figure/.test(html) ? `<div class="p">${html}</div>` : `<p>${html}</p>`);
      }
      depth--; return out.join("\n");
    }

    // what is defined somewhere in the text and used elsewhere: footnotes and the targets of links; comments that hide lines of their own
    const lines = [], raw = text.replace(/\r\n?/g, "\n").replace(/\u0000/g, "\ufffd").split("\n").map(l => l.includes("\t") ? l.replace(/^[ \t]+/, w => { let n = 0; for (const c of w) n += c === "\t" ? tab - n % tab : 1; return " ".repeat(n); }) : l);
    let fence = null;
    for (let i = 0; i < raw.length; i++) {
      const l = raw[i], f = /^ {0,3}(`{3,}|~{3,})/.exec(l); let m;
      if (f && (!fence || (f[1][0] === fence[0] && f[1].length >= fence.length && !l.slice(f[0].length).trim()))) fence = fence ? null : f[1];
      if (fence || f) { lines.push(l); continue; }
      if ((m = /^\[\^([^\]\s]+)\]:[ \t]*(.*)$/.exec(l))) { const own = [m[2]]; while (i + 1 < raw.length && (indent(raw[i + 1]) >= 2 && !blank(raw[i + 1]) || (blank(raw[i + 1]) && indent(raw[i + 2] || "") >= 4) || (!blank(raw[i + 1]) && !blank(raw[i]) && !/^\[/.test(raw[i + 1]) && !starts(raw[i + 1])))) own.push(raw[++i].replace(/^ {1,4}/, "")); notes.set(m[1], own); lines.push(""); continue; }
      if ((m = /^ {0,3}\[([^\]^][^\]]*)\]:[ \t]*(?:<([^<>]*)>|(\S+))(?:[ \t]+(?:"[^"]*"|'[^']*'|\([^)]*\)))?[ \t]*(?:\{[^{}]*\})?[ \t]*$/.exec(l))) { links.set(m[1].toLowerCase().replace(/\s+/g, " ").trim(), m[2] !== undefined ? m[2] : m[3]); lines.push(""); continue; }
      lines.push(l);
    }
    let html = blocks(lines);
    if (used.length) { const said = []; for (let n = 0; n < used.length; n++) said.push(`<li>${blocks(notes.get(used[n]), true)}</li>`); html += `\n<ol class="notes">${said.join("")}</ol>`; }
    return html;
  }
  return { render };
});
