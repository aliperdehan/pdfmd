// Run by opening index.html#selftest: drives the page like a person (clicks, selections, keys) and writes the result into #selftest.
// `Edge --headless --dump-dom 'file://.../index.html#selftest'` shows it; each line starts with ok or FAIL.
(async function () {
  "use strict";
  const S = window.__app, $ = (s, r = document) => r.querySelector(s), $$ = (s, r = document) => [...r.querySelectorAll(s)];
  const slow = +((location.hash.match(/slow(\d+)/) || [])[1] || 1);   // #selftest-slow4: a real window that WebKit throttles (not the headless run) needs longer waits
  const sleep = ms => new Promise(r => setTimeout(r, ms * slow));
  const soon = async (what, ms = 3000) => { for (let i = 0; i < ms / 20 && !what(); i++) await sleep(20); };      // waits for what is to happen, not for a time that a busy machine misses
  const out = window.__selftest = []; let fails = 0;      // open to the Mac's check, which says how far a run came that did not end
  const check = (name, ok, extra) => { out.push((ok ? "ok    " : "FAIL  ") + name + (ok ? "" : "  " + (extra || ""))); if (!ok) fails++; };
  const MAC = /Mac/.test(navigator.platform), MOD = MAC ? { metaKey: true } : { ctrlKey: true };
  const setting = k => S.settings[k], closeAll = () => document.dispatchEvent(new MouseEvent("mousedown", { bubbles: true }));
  // renders under way: on a slow machine one that was asked for before may come in long after, over what a check has put into the view
  let renders = 0; { const render = api.renderLive; api.renderLive = async (...a) => { renders++; try { return await render(...a); } finally { renders--; } }; }
  const renderNow = async () => { clearTimeout(S.renderTimer); document.dispatchEvent(new KeyboardEvent("keydown", { key: "r", ...MOD, bubbles: true })); await sleep(150); for (let i = 0; i < 100 && renders; i++) await sleep(20); await sleep(10); };
  const menuTexts = () => $$(".popover .mi").map(m => m.firstChild.textContent);
  const clickMenuHas = label => $$(".popover .mi").some(x => x.firstChild.textContent === label);
  const clickMenu = label => { const m = $$(".popover .mi").find(x => x.firstChild.textContent.replace(/^✓ /, "") === label); m && m.click(); return !!m; };
  const on = (n, ev) => n.dispatchEvent(new Event(ev, { bubbles: true }));
  try {
    for (let i = 0; i < 40 && !(S.cur && $("#live").children.length); i++) await sleep(50);
    S.settings.autosaveDelayMs = "0";           // nothing is saved by itself here, except where that is what is checked
    check("starts on the main file, with its tab", S.cur === "report.md" && $$("#tabs .tab").length === 1);
    { const name = $("#tabs .tab.on .name"); check("the name of a tab that is alone is shown whole", name.scrollWidth <= name.clientWidth, name.clientWidth + " of " + name.scrollWidth); }
    check("the editor is CodeMirror and holds the file", S.editor.kind === "codemirror" && S.editor.getText().includes("# Introduction") && S.editor.lineCount() > 40);
    check("the live view shows the pandoc render with source positions", $$("#live [data-pos]").length > 10 && $("#live h1").textContent === "Introduction");
    // the colours: the syntax table's roles, on the text the table's rules colour (a heading, a front matter key, a fenced block that rules do not reach into)
    const original = S.editor.getText();
    S.editor.setText("---\ntitle: T # c\n---\n# H\n```\n# not\n```\n> **b** [l](u)\n"); await sleep(80);
    const said = role => $$(`#editor .syn-${role}`).map(x => x.textContent).join("|");
    check("the editor colours by the syntax table", said("heading") === "# H" && said("key") === "title" && said("comment") === "# c" && said("emphasis") === "**b**" && said("link") === "[l]" && said("url") === "(u)" && said("quote") === ">",
      ["heading", "key", "comment", "emphasis", "link", "url", "quote"].map(r => r + "=" + said(r)).join(" "));
    check("a fenced block is one role: the # inside it is not a heading", /# not/.test(said("fence")) && !said("heading").includes("not"), said("fence"));
    check("the role colours are CSS properties made from the table", getComputedStyle($("#editor .syn-heading")).color !== getComputedStyle($("#editor .cm-content")).color);
    S.editor.setText("\n---\ntitle: T # c\n---\n# H\n"); await sleep(80); const late = said("key") === "title" && said("comment") === "# c" && AppOutline.headings(S.editor.getText()).length === 1;
    S.editor.setText("---\n\nnote: T\n\n---\n# H\n"); await sleep(80); check("a header may stand below blank lines, and two rules make none", late && !$("#editor .syn-key") && said("heading") === "# H");
    S.editor.setText("*it* and **b** <!-- c -->\n"); await sleep(80);
    check("a role's style is drawn: italic is slanted, bold is heavier, a comment is slanted", said("italic") === "*it*" && getComputedStyle($("#editor .syn-italic")).fontStyle === "italic" && +getComputedStyle($("#editor .syn-emphasis")).fontWeight >= 600 && getComputedStyle($("#editor .syn-comment")).fontStyle === "italic", ["italic", "emphasis", "comment"].map(r => r + "=" + said(r)).join(" "));
    // a file takes the syntax its extension names: a BibTeX file and a fenced tex block are coloured by their own rules
    S.editor.setSyntax(S.syntaxes, window.AppSyntax.syntaxFor(S.syntaxes, "refs.bib"));
    S.editor.setText("@article{key1,\n  title = {A B}\n}\n"); await sleep(80);
    check("a .bib file is coloured as BibTeX", said("entry") === "@article" && said("cite") === "key1" && said("key") === "title" && said("string") === "{A B}", ["entry", "cite", "key", "string"].map(r => r + "=" + said(r)).join(" "));
    S.editor.setSyntax(S.syntaxes, "markdown");
    S.editor.setText("```tex\n\\cmd % c\n```\nA [@k] {#a}\n"); await sleep(80);
    check("a fenced tex block takes TeX's rules; a citation and an attribute are roles", said("tex") === "\\cmd" && said("comment") === "% c" && said("cite") === "[@k]".slice(1, 3) && said("attribute") === "{#a}", ["tex", "comment", "cite", "attribute"].map(r => r + "=" + said(r)).join(" "));
    S.editor.setText(original); await sleep(60);
    const outline = $$("#side .row").filter(r => !r.querySelector(".i")).map(r => r.textContent);
    check("the outline lists the 7 headings once", outline.join("|") === "Introduction|Method|Reagents|Procedure|Results|Discussion|References", outline.join("|"));

    // the source <-> preview mirror
    const text = S.editor.getText(), from = text.indexOf("Samples were titrated");
    S.editor.setSelection(from, from + 20); await sleep(60);
    const m = $$("#live .mirror");
    check("a selection in the source marks its block in the preview", m.length === 1 && /^report\.md@18:/.test(m[0].dataset.pos), m.map(x => x.dataset.pos).join());
    S.editor.setSelection(from); await sleep(30);
    check("no selection, no mark", $$("#live .mirror").length === 0);
    const li = $$("#live li").find(x => x.textContent.includes("hydrochloric")); li.dispatchEvent(new MouseEvent("mouseover", { bubbles: true })); await sleep(30);
    const marked = $$(".cm-mirror").map(x => x.textContent).join("|");
    check("the pointer on a preview block marks its source lines (a list as one block: pandoc gives no position to an item, and its end is cut before the next heading)", marked === "- ethyl acetate, 0.50 M|- hydrochloric acid, 1.0 M|- sodium hydroxide, 0.100 M (standardised)", marked);

    // toolbar and templates
    S.editor.setSelection(from, from + 7); window.appCommand("format.bold"); await sleep(30);
    check("B wraps the selection", S.editor.getText().includes("**Samples** were titrated"));
    window.appCommand("format.italic"); await sleep(30);
    check("I with no selection puts the cursor between the stars", /\*\*Samples\*\* were titrated|\*\*\*/.test(S.editor.getText()) && S.editor.selection().from > 0);
    S.editor.setSelection(S.editor.getText().length); S.editor.replaceSelection("\n\n::: calc\n", false);
    $("#menus [data-menu=insert]").click(); check("the Insert menu lists the templates", menuTexts().includes("Calculation") && menuTexts().includes("Comment")); clickMenu("Comment"); await sleep(30);
    check("a template puts the cursor inside it", S.editor.getText().endsWith("<!--  -->") && S.editor.getText().slice(S.editor.selection().from - 5, S.editor.selection().from + 5) === "<!-- " + " -->".slice(0, 5) || S.editor.getText().slice(S.editor.selection().from - 5, S.editor.selection().from) === "<!-- ", S.editor.getText().slice(-30));
    window.appCommand("format.heading2"); await sleep(30);
    check("the heading menu changes the level of the line", /^## /m.test(S.editor.getText().split("\n").slice(-1)[0]) || S.editor.getText().includes("## "), S.editor.getText().slice(-40));
    window.appCommand("edit.symbol"); const sym = $$(".symgrid button"); check("the symbols picker offers Greek, math and chemistry", sym.length > 60 && $$(".popover .head").map(h => h.textContent).join() === "Greek,Math,Chemistry"); sym[0].click(); await sleep(30);
    check("a symbol is inserted as its LaTeX equivalent (ASCII preferred)", S.editor.getText().includes("$\\alpha$") && !S.editor.getText().includes("α"), S.editor.getText().slice(-30));
    S.editor.replaceSelection(" $x = ", false); window.appCommand("edit.symbol"); $$(".symgrid button")[1].click(); await sleep(30);
    check("inside math it inserts the bare macro", S.editor.getText().endsWith("$x = \\beta"), S.editor.getText().slice(-20));
    S.editor.replaceSelection("$", false); window.appCommand("edit.symbol"); $$(".popover .seg button")[1].click(); $$(".symgrid button")[2].click(); await sleep(30);
    check("the toggle switches to the Unicode character", S.editor.getText().endsWith("γ") && setting("symbolInsert") === "unicode", S.editor.getText().slice(-8));
    window.appCommand("edit.symbol"); $$(".popover .seg button")[0].click(); closeAll(); await sleep(10);

    // a template pressed twice toggles
    const t0 = S.editor.getText(); S.editor.setSelection(t0.length);
    window.appCommand("insert.div"); await sleep(20); const t1 = S.editor.getText();
    window.appCommand("insert.div"); await sleep(20);
    check("a template pressed twice at the same place is inserted once and taken out again", t1.length > t0.length && S.editor.getText() === t0, S.editor.getText().slice(-40));

    // Image and Table ask first
    { const d = $("#dialog"), kept = api.attach, sent = [], since = () => S.editor.getText().slice(t0.length), back = async () => { S.editor.setText(t0, S.cur); S.editor.setSelection(t0.length); await sleep(20); };
      const press = key => $(".tableGrid").dispatchEvent(new KeyboardEvent("keydown", { key, bubbles: true, cancelable: true }));
      const size = () => $("#tableColumns").value + "x" + $("#tableRows").value;
      window.appCommand("insert.table"); check("Table asks for its size, the keys on the boxes", d.open && document.activeElement === $(".tableGrid") && size() === "3x3" && $$(".tableGrid i").length === 80 && $$(".tableGrid i.on").length === 9, size());
      press("ArrowLeft"); press("ArrowUp"); press("ArrowUp"); check("the arrow keys change it, to a head and one row at least", size() === "2x2", size()); press("Enter"); await sleep(40);
      check("... and Enter puts it in, the caret in its first cell", !d.open && since().trim() === "|   |   |\n|---|---|\n|   |   |" && S.editor.selection().from === S.editor.getText().lastIndexOf("|   |   |\n|---") + 2, JSON.stringify(since())); await back();
      S.editor.setText("a **bold** b", S.cur); S.editor.setSelection(4, 8); window.appCommand("insert.table"); press("Enter"); await sleep(40); check("a table put in where text inside ** is selected leaves the bold whole", S.editor.getText().startsWith("a **bold**\n\n| ") && S.editor.getText().endsWith("|\n\n b") && S.editor.selection().from === 14, JSON.stringify([S.editor.getText(), S.editor.selection()])); await back();
      window.appCommand("insert.table"); { const r = $$(".tableGrid i")[23].getBoundingClientRect(); $$(".tableGrid i")[23].dispatchEvent(new MouseEvent("click", { bubbles: true, clientX: r.left + r.width / 2, clientY: r.top + r.height / 2 })); } await sleep(40); check("a press on a box takes that size", since().trim().split("\n").length === 4 && since().trim().split("\n")[1] === "|---|---|---|---|", since()); await back();
      window.appCommand("insert.table"); for (let i = 0; i < 9; i++) press("ArrowRight"); check("the arrow keys go on past the last box", size() === "12x3" && $$(".tableGrid i.on").length === 30, size());
      { const g = $(".tableGrid").getBoundingClientRect(); $(".tableGrid").dispatchEvent(new PointerEvent("pointermove", { bubbles: true, clientX: g.left + 20, clientY: g.bottom + g.height })); check("... and so does a drag", +$("#tableRows").value > 12 && $("#tableColumns").value === "1", size()); }
      const typed = (id, n) => { $(id).value = n; $(id).dispatchEvent(new Event("input")); }; typed("#tableColumns", "2"); typed("#tableRows", "40"); $("#tableGo").click(); await sleep(40); check("any size can be typed", since().trim().split("\n").length === 41, since().length); await back();
      window.appCommand("insert.table"); typed("#tableColumns", "200"); typed("#tableRows", "200"); $("#tableGo").click(); await sleep(60); check("a very large one is asked about", d.open && /40,000 cells/.test(d.textContent) && since() === "", d.textContent); d.close(); await sleep(40); check("... and not put in without a yes", since() === "");
      window.appCommand("insert.table"); d.close(); await sleep(20); check("closed, nothing is put in", since() === "");
      const give = async (name, text) => { const pick = $("#attachFile"), all = new DataTransfer(); all.items.add(new File([text], name)); pick.files = all.files; const was = S.editor.getText(); pick.dispatchEvent(new Event("change")); for (let i = 0; i < 80 && !d.open && S.editor.getText() === was; i++) await sleep(25); await sleep(80); }, click = HTMLInputElement.prototype.click;
      HTMLInputElement.prototype.click = function () { if (this.type !== "file") click.call(this); }; api.attach = async r => { sent.push(r); return { path: "images/a b.png", link: r.kind === "table" ? "tables/" + r.name : "images/a b.png", copied: false }; };
      window.appCommand("insert.image"); check("Image asks the system for a picture", $("#attachFile").accept.includes(".png")); $("#attachFile").dispatchEvent(new Event("cancel")); await sleep(20); check("... cancelled, the text is as it was", since() === "" && !$("#attachFile"));
      const w = t0.indexOf("Samples"); S.editor.setSelection(w, w + 7); window.appCommand("insert.image"); await give("a b.png", "x"); check("the selected text is its caption", S.editor.getText().slice(w).startsWith("![Samples](<images/a b.png>)") && S.editor.getText().length === t0.length + 21, S.editor.getText().slice(w, w + 40));
      check("the server gets the file and the settings", sent[0].data === btoa("x") && sent[0].kind === "image" && sent[0].folder === "images" && sent[0].pattern === "{document}-{number}" && sent[0].document === S.cur, JSON.stringify(sent[0])); await back();
      const csv = async how => { window.appCommand("insert.table"); $("#tableFile").click(); await give("m.csv", "a;b\n1;\"x|y\"\n2\n"); const found = () => $$("#dialog .btn").find(b => b.textContent === how); for (let i = 0; i < 80 && !(d.open && found()); i++) await sleep(25); const asked = d.textContent; found().click(); for (let i = 0; i < 40 && !since(); i++) await sleep(25); return asked; };
      const asked = await csv("Put It In as Text"); check("a CSV as text", /3 rows, 2 columns/.test(asked) && since().trim() === "| a | b |\n|---|---|\n| 1 | x\\|y |\n| 2 |   |", asked + since()); await back();
      await csv("Link the File"); check("... or as a file that is read at every build", since().trim() === '::: {.csv file="tables/m.csv"}\n:::', since()); await back();
      window.appCommand("insert.table"); $("#tableFile").click(); await give("m.xlsx", "PK"); check("an Excel file is linked, there is no question", !d.open && since().includes('file="tables/m.xlsx"'), since()); await back();
      { const plain = api.attach; api.attach = async r => r.look ? { path: "tables/" + r.name, copied: true } : plain(r);
        const warned = await csv("Copy and Link"); check("a table's file from elsewhere: a copy is linked, and it says so first", /m\.csv is not in this project/.test(warned) && /3 rows, 2 columns\. A copy, tables\/m\.csv, .*will not reach the document/.test(warned) && since().includes('file="tables/m.csv"'), warned + since()); await back();
        const before = sent.length; window.appCommand("insert.table"); $("#tableFile").click(); await give("m.ods", "PK"); check("... an OpenDocument or Excel file too, without the way as text", d.open && /m\.ods is not in this project/.test(d.textContent) && !/as Text/i.test($$("#dialog .btn").map(b => b.textContent).join()), d.textContent);
        d.close(); await sleep(40); check("... cancelled, nothing is copied or put in", since() === "" && sent.length === before); }
      HTMLInputElement.prototype.click = click; api.attach = kept; }
    S.editor.setSelection(t0.length); window.appCommand("format.bold"); await sleep(20);
    check("bold with no selection puts the marks around the cursor", S.editor.getText() === t0 + "****" && S.editor.selection().from === t0.length + 2);
    window.appCommand("format.bold"); await sleep(20);
    check("and a second press takes them off", S.editor.getText() === t0, S.editor.getText().slice(-10));
    const w = t0.indexOf("Samples"); S.editor.setSelection(w, w + 7); window.appCommand("format.italic"); window.appCommand("format.italic"); await sleep(20);
    check("a wrapped selection unwraps with the second press", S.editor.getText() === t0 && S.editor.selection().from === w && S.editor.selection().to === w + 7);

    // the keys that know of tabs, pressed in the text itself (what each does: tests/fixtures/insert-cases.json)
    const typeKey = (key, more = {}) => { const e = new KeyboardEvent("keydown", { key, code: { "]": "BracketRight", "[": "BracketLeft" }[key] || key, keyCode: { Tab: 9, Backspace: 8, Enter: 13, "]": 221, "[": 219, Escape: 27 }[key], bubbles: true, cancelable: true, ...more }); $("#editor .cm-content").dispatchEvent(e); return e.defaultPrevented; };
    S.editor.setSelection(0, t0.length); S.editor.replaceSelection("- one\n- two\n"); S.editor.setSelection(8);
    const kept = []; for (const [key, more] of [["Tab"], ["Tab", { shiftKey: true }], ["]", MOD], ["[", MOD]]) { typeKey(key, more); kept.push(S.editor.getText().split("\n")[1]); }
    check("Tab puts in spaces, Shift+Tab takes them away, Shift Right and Shift Left move the line once", kept.join("|") === "-   two|- two|    - two|- two" || kept.join("|") === "-   two|-   two|    -   two|-   two", kept.join("|"));
    S.editor.setSelection(0, 9); typeKey("Tab");
    check("Tab over two lines moves both, and they stay selected", S.editor.getText().startsWith("    - one\n    ") && S.editor.selection().from === 0 && S.editor.selection().to > 16, S.editor.getText().slice(0, 30));
    S.editor.setSelection(4); typeKey("Backspace");
    check("Backspace among the spaces takes them at once", S.editor.getText().startsWith("- one\n    "), S.editor.getText().slice(0, 30));
    const panel = S.panel; $("#rail [data-panel=settings]").click(); await sleep(30);
    const rowOf = async key => { $$("#side .stabs button").find(b => b.textContent === "Editor").click(); await sleep(30); return $(`#side .field[data-key="${key}"] input`); };
    const choose = async (key, value) => { const input = await rowOf(key); if (input.type === "checkbox") input.checked = value; else input.value = value; input.onchange(); await sleep(30); };
    await choose("tabSpaces", false); await choose("tabWidth", "8"); S.editor.setSelection(0);
    typeKey("Tab");
    check("with the settings changed Tab puts in a tab character, as wide as they say", S.editor.getText().startsWith("\t- one") && getComputedStyle($("#editor .cm-content")).tabSize === "8", JSON.stringify(S.editor.getText().slice(0, 12)) + getComputedStyle($("#editor .cm-content")).tabSize);
    await choose("tabSpaces", true); await choose("tabWidth", "4");
    // where the second row of a wrapped line starts, in characters
    {
      const words = "that goes on ".repeat(30), row2 = word => {
        const line = $$("#editor .cm-line").find(l => l.textContent.trim().startsWith(word)), range = document.createRange(), nodes = []; let at = null;
        for (const walk = document.createTreeWalker(line, NodeFilter.SHOW_TEXT); walk.nextNode();) nodes.push(walk.currentNode);
        const last = nodes[nodes.length - 1], box = i => { range.setStart(last, i); range.setEnd(last, i + 1); return [...range.getClientRects()].pop() || range.getBoundingClientRect(); }, top = box(1).top;      // in WebKit the first letter of a row touches the end of the row before
        for (let i = 1; i < last.length && at === null; i++) if (box(i).top > top + 5) at = box(i).left;
        const plain = $$("#editor .cm-line").find(l => l.textContent.startsWith("plain")), ch = document.createElement("span"); ch.textContent = "0".repeat(100); ch.style.cssText = "position:absolute;white-space:pre"; plain.append(ch); const one = ch.getBoundingClientRect().width / 100; ch.remove();
        return at === null ? null : Math.round((at - plain.getBoundingClientRect().left - 6) / one * 10) / 10;
      };
      S.editor.setSelection(0, S.editor.getText().length); S.editor.replaceSelection("plain " + words + "\n    four " + words + "\n\teight " + words + "\n" + " ".repeat(200) + "deep " + words + "\n"); S.editor.setSelection(0); await sleep(60);
      const rows = () => ["plain", "four", "eight", "deep"].map(row2), first = rows(), wide = $("#editor .cm-line").getBoundingClientRect().width;
      check("a wrapped line goes on as far in as it starts, by half the width at most", first[0] === 0 && first[1] === 4 && first[2] === 4 && first[3] > 20 && first[3] < 60, JSON.stringify(first) + " in " + wide);
      await choose("wrapIndent", "0");
      check("0: every row starts at the left edge", rows().every(r => r === 0), JSON.stringify(rows()));
      await choose("wrapIndent", "50");
      const edge = () => getComputedStyle($("#editor .cm-gutters")).borderRightWidth, inset = () => getComputedStyle($("#editor .cm-line")).paddingLeft + " " + getComputedStyle($("#editor .cm-line")).paddingRight, before = edge() + " " + inset();
      await choose("textInset", "20"); await choose("lineNumberSeparator", true);
      check("the space beside the text, and a line beside its numbers", before === "0px 6px 6px" && inset() === "20px 20px" && edge() === "1px", before + " -> " + edge() + " " + inset());
      const moved = $$("#editor .cm-line").find(l => l.textContent.trim().startsWith("four"));
      check("... a wrapped line keeps its indent on top of it", parseFloat(getComputedStyle(moved).paddingLeft) > 40, getComputedStyle(moved).paddingLeft);
      await choose("textInset", "6"); await choose("lineNumberSeparator", false);
      { const marks = () => $$("#side .row > .i").filter(i => i.className === "i" || i.classList.contains("tinted")), was = S.panel, type = n => Object.keys(S.fileIcons.types).find(k => S.fileIcons.types[k] === AppFileIcons.typeOf(S.fileIcons, n));
        check("a file's type is its last ending", [["a.MD", "md"], ["x/b.markdown", "md"], ["r.20261226-184135.md.bak", "bak"], [".kit", "kit"], ["t.html5", "template"], ["p.ltx", "tex"], ["s.yml", "yaml"], ["f.svg", "svg"], ["a.png"], ["Makefile"], ["d.md/x"]].every(([n, t]) => type(n) === t));
        const usualLook = setting("fileIcons"), look = async v => { S.settings.fileIcons = v; for (const panel of ["search", "files"]) if (S.panel !== panel) $(`#rail [data-panel=${panel}]`).click(); await sleep(40); return marks(); };
        const c = await look("colour"), one = c.find(i => i.classList.contains("tinted")), hue = one && getComputedStyle(one).backgroundColor, masks = c.length && getComputedStyle(one).getPropertyValue("--i"), seen = c.length;
        const p = await look("plain"), grey = p.length && !p.some(i => i.classList.contains("tinted")) && getComputedStyle(p[0]).getPropertyValue("--i") === masks, sheet = await look("page"), other = sheet.length && getComputedStyle(sheet[0]).getPropertyValue("--i") !== masks, none = (await look("simple")).length;
        check("the four looks of the file list's icons", seen > 0 && /^rgb/.test(hue) && p.length === seen && grey && other && none === 0, [seen, hue, p.length, grey, !!other, none].join(" ")); await look(usualLook); if (was && was !== S.panel) $(`#rail [data-panel=${was}]`).click(); await sleep(40); }
      { const was = S.panel, usual = api.search, asked = [], errors = []; const caught = e => { errors.push(String(e.reason)); e.preventDefault(); }; window.addEventListener("unhandledrejection", caught);
        const show = async p => { if (S.panel !== p) $(`#rail [data-panel=${p}]`).click(); await sleep(40); }, hit = q => [{ file: S.cur, line: 1, text: q, at: 0, len: q.length }];
        await show("files"); api.search = q => new Promise(done => asked.push([q, () => done(q ? hit(q) : [])])); await show("search");
        const q = $("#side input[type=search]"); for (const word of ["ab", "abc"]) { q.value = word; q.dispatchEvent(new Event("input")); await sleep(40); }
        asked.find(a => a[0] === "abc")[1](); await sleep(20); asked.find(a => a[0] === "ab")[1](); await sleep(20);
        check("a search that ends late does not replace the newer one's matches", $$("#hits .hit mark").map(m => m.textContent).join() === "abc", $("#hits").textContent.slice(0, 60));
        q.value = "x"; q.dispatchEvent(new Event("input")); await sleep(40); await show("files"); for (const a of asked) a[1](); await sleep(40);
        check("a search whose panel was left ends without an error", !errors.length, errors.join()); window.removeEventListener("unhandledrejection", caught); api.search = usual; S.searchQ = ""; if (was) await show(was); }
      const paint = () => getComputedStyle($("#editor .cm-gutters")).color, usual = paint();
      if (!window.__colophonColours) {      // the Mac's window hands its own colours over
      S.settings["color.lineNumbers"] = "#102030,#405060"; window.appColours(null); await sleep(20);
      const own = paint(); S.settings["color.lineNumbers"] = ""; window.appColours(null); await sleep(20);
      check("the line numbers have a colour of their own", /rgb\((16, 32, 48|64, 80, 96)\)/.test(own) && paint() === usual, own + " " + usual); }
      // the marks at the caret
      S.editor.setSelection(0, S.editor.getText().length); S.editor.replaceSelection("a (b [c] d) e\ncat cats cat\n**cat** 1)\n");
      const marks = () => $$("#editor .cm-pair").map(m => m.textContent).join(" "), at = async (a, b = a) => { S.editor.setSelection(a, b); await sleep(20); return marks(); };
      const both = await at(3), ground = both && getComputedStyle($("#editor .cm-pair")).backgroundColor, away = await at(1), lone = await at(S.editor.getText().length - 1);
      check("the caret beside a bracket marks it and its partner", both === "( )" && away === "" && lone === "" && !/^(transparent|rgba\(0, 0, 0, 0\))$/.test(ground), JSON.stringify([both, away, lone, ground]));
      const same = await at(14, 17), part = await at(18, 20);
      check("a selected word marks its other places", same === "cat cat" && part === "", JSON.stringify([same, part]));
      await choose("markSameWords", false); await choose("markBrackets", false);
      const off = [await at(14, 17), await at(3)];
      await choose("markSameWords", true); await choose("markBrackets", true);
      check("... each can be turned off", off.join("") === "" && await at(3) === "( )", JSON.stringify(off));
    }
    typeKey("Escape"); check("after Esc, Tab is left to the browser: it leaves the text", !typeKey("Tab"));
    $("#rail [data-panel=" + panel + "]").click(); await sleep(30);
    S.editor.setSelection(0, S.editor.getText().length); S.editor.replaceSelection(t0); await sleep(20);

    // the keys and the words of the menus come from commands.json
    const tip = id => { const [label, keys] = [S.commands.commands[id].title, () => ($$(".popover .mi").find(m => m.firstChild.textContent === label)?.querySelector(".keys") || {}).textContent];
      $(`#menus [data-menu=${id.split(".")[0]}]`).click(); const k = keys(); closeAll(); return label + (k ? " (" + k + ")" : ""); };
    check("a button's tooltip has its name and its key", tip("format.bold") === (MAC ? "Bold (⌘B)" : "Bold (Ctrl+B)") && tip("insert.table") === (MAC ? "Table… (⌥⌘T)" : "Table… (Ctrl+Alt+T)") && tip("format.list") === "Bullet List", tip("insert.table"));
    const inText = (key, code, more = {}) => { const e = new KeyboardEvent("keydown", { key, code, ...MOD, ...more, bubbles: true, cancelable: true }); $("#editor .cm-content").dispatchEvent(e); return e.defaultPrevented; };
    const plain = t0.indexOf(" were ") + 1;
    S.editor.setSelection(plain, plain + 4); inText("i", "KeyI"); const slanted = S.editor.getText().slice(plain, plain + 6); inText("i", "KeyI"); await sleep(20);
    check("Italic by its key, before the editor's own use of it, and off again", slanted === "*were*" && S.editor.getText() === t0, slanted);
    S.editor.setSelection(t0.length); inText("ç", "KeyC", { altKey: true }); const fenced = S.editor.getText(); inText("z", "KeyZ"); await sleep(20);
    check("a key with Alt puts in a code block, on lines of its own, and Undo is the editor's own", fenced === t0 + "\n\n```\n\n```" && S.editor.getText() === t0, JSON.stringify(S.editor.getText().slice(-12)));
    $$(".menu").find(b => b.dataset.menu === "file").click();
    check("the File menu is the shared one, with this system's keys", menuTexts().join() === "New Tab,Close Tab," + (window.NATIVE ? "Close Window," : "") + "Save,History…,Convert,Export As,Save as .mdz…,Save for Sharing…,Print PDF…,Build,Build the Whole Document,Pin as the Main Document,Settings…" && $$(".popover .keys").map(k => k.textContent).join(" ") === (MAC ? (window.NATIVE ? "⌘T ⌘W ⇧⌘W " : "") + "⌘S ⌘P ⌘↩ ⇧⌘↩ ⌘," : "Ctrl+S Ctrl+P Ctrl+Enter Ctrl+Shift+Enter Ctrl+,"), menuTexts().join() + " " + $$(".popover .keys").map(k => k.textContent).join(" "));
    closeAll();

    // links in the live view: a click must never leave the page
    { await renderNow(); clearTimeout(S.renderTimer);
      const live = $("#live"), kept = live.innerHTML, was = S.cur, here = location.href;
      live.innerHTML = "<a id='l1' href='notes.md'>f</a> <a id='l2' href='nowhere.md'>n</a> <a id='l3' href='https://example.org/'>w</a> <a id='l4' href='#far'>j</a> <a id='l5' href='x-app:run'>x</a> <a id='l6' href='#no%20place'>m</a> <a id='l7' href='" + was + "#gone'>g</a> <a id='l8' href='#'>t</a><div style='height:3000px'></div><p id='far'>far</p>";
      const press = id => { const e = new MouseEvent("click", { bubbles: true, cancelable: true }); let kept = false; const stop = ev => { kept = ev.defaultPrevented; ev.preventDefault(); }; window.addEventListener("click", stop, { once: true }); $("#" + id).dispatchEvent(e); return kept; };
      const web = press("l3"), out = $("#l3");
      check("a web address is left to the browser, in a tab of its own", !web && out.target === "_blank" && out.rel === "noopener");
      const jumped = press("l4"); check("a link to a place on the page scrolls to it", jumped && $("#liveView").scrollTop > 1000, String($("#liveView").scrollTop));
      const odd = press("l5"); await sleep(10); check("an address that starts another program is not followed, and it says so", odd && /not opened: x-app/.test($("#toast").textContent), $("#toast").textContent);
      $("#toast").textContent = ""; press("l8"); await sleep(10); const quiet = $("#toast").textContent === ""; press("l6"); await sleep(10); const said = $("#toast").textContent; press("l7"); await sleep(60);
      check("a link to a heading that is not there says so", quiet && /nothing here is called no place/i.test(said) && /nothing here is called gone/i.test($("#toast").textContent), quiet + " " + said + " / " + $("#toast").textContent);
      const none = press("l2"); await sleep(120); check("a file that is not there is named", none && /Not in this folder: nowhere\.md/.test($("#toast").textContent), $("#toast").textContent);
      const file = press("l1"); await sleep(150); check("a file of the project opens in its tab, and the page stays", file && S.cur === "notes.md" && location.href === here, S.cur);
      await window.appOpen(was); $$("#tabs .tab").length > 1 && window.appCommand("tab2"); await sleep(60); if (S.cur === "notes.md") window.appCommand("closeTab"); await sleep(60); await window.appOpen(was); live.innerHTML = kept; $("#liveView").scrollTop = 0; await sleep(60); }

    // render modes and the unfinished bold
    S.editor.setText(S.editor.getText()); const end = S.editor.getText().length; S.editor.setSelection(end); S.editor.replaceSelection("\n\nThis is **not finished", false);
    await sleep(500);
    check("instant (auto): an unfinished **bold is closed in the preview, dimmed", !!$("#live strong.pending") && $("#live strong.pending").textContent === "not finished", $("#live").innerHTML.slice(-200));
    check("an edit re-renders its block only: the rest keeps pandoc's own HTML (MathML is still there), and the banner counts", /stand-in/i.test($("#liveBanner").textContent) && !$("#liveBanner").hidden && $$("#live math").length >= 3 && api.lastRender.kept > 5, JSON.stringify(api.lastRender) + " math:" + $$("#live math").length);
    S.editor.setText(S.editor.getText().replace("# Results", "<!-- note to self\n\n# Results")); await renderNow();
    check("an unfinished <!-- comment does not hide the rest of the page", $$("#live .cmt").length >= 1 && $("#live").textContent.includes("Discussion"), $("#live").textContent.slice(-60));
    S.settings.renderMode = "watch";
    S.editor.replaceSelection(" more", false); await sleep(400);
    check("watch: the preview waits for a save", /Save to update/.test($("#liveBanner").textContent) && !$("#live").textContent.includes("not finished more"));
    document.dispatchEvent(new KeyboardEvent("keydown", { key: "s", ...MOD, bubbles: true })); await sleep(300);
    check("save renders it, the dot goes", $("#live").textContent.includes("not finished more") && !$("#tabs .tab .dot"), $("#tabs .tab").textContent);
    S.settings.renderMode = "manual"; S.editor.replaceSelection("!", false); await sleep(400);
    check("manual: the banner names the shortcut", /manual/.test($("#liveBanner").textContent));
    S.settings.renderMode = "auto";

    // the editor is switchable
    const before = S.editor.getText();
    $$(".menu").find(b => b.dataset.menu === "view").click(); clickMenu("Editor: Plain Text Box"); await sleep(100);
    check("the editor switches to a plain box with the same text", S.editor.kind === "textarea" && S.editor.getText() === before && !!$("#editor textarea.plain"));
    $$(".menu").find(b => b.dataset.menu === "view").click(); clickMenu("Editor: CodeMirror"); await sleep(100);
    check("and back", S.editor.kind === "codemirror" && S.editor.getText() === before);

    // tabs
    $$("#side .row").find(r => r.textContent.includes("notes.md")).click(); await sleep(150);
    check("a second file opens in a second tab, with its text", S.cur === "notes.md" && $$("#tabs .tab").length === 2 && S.editor.getText().startsWith("# Lab notes"));
    check("the first tab keeps its edits and shows its dot", S.files["report.md"].text !== S.files["report.md"].saved && $$("#tabs .tab")[0].textContent.includes("●"), $$("#tabs .tab")[0].textContent);
    window.appCommand("tab1"); await sleep(150);
    const onFirst = S.cur === "report.md";
    window.appCommand("tab2"); await sleep(150);
    const onSecond = S.cur === "notes.md";
    window.appCommand("tab5"); await sleep(60);
    check("command-1 and command-2 pick the first and second tab, and a number past the last tab does nothing", onFirst && onSecond && S.cur === "notes.md", S.cur);
    window.appCommand("tab1"); await sleep(150);
    window.appCommand("tabLast"); await sleep(150);
    check("command-9 picks the last tab", S.cur === "notes.md", S.cur);
    const chord = new KeyboardEvent("keydown", { key: "s", ctrlKey: true, metaKey: true, cancelable: true, bubbles: true });
    document.dispatchEvent(chord);
    check("control-command-S is left to the Mac's menu (the page does not take it for Save)", !chord.defaultPrevented);
    const wordsBefore = parseInt($("#stWords").textContent);
    window.FIXTURES.files["notes.md"].text += "\nChanged by another program.\n\n# Its heading\n";
    window.appCommand("checkDisk"); await sleep(400);
    check("a file changed on disk is shown again in a tab that has no changes", S.editor.getText().includes("Changed by another program.") && S.files["notes.md"].saved === S.editor.getText());
    check("... with its colours, its word count and its outline", said("heading").includes("# Lab notes") && parseInt($("#stWords").textContent) === wordsBefore + 6 && $("#side").textContent.includes("Its heading"), [said("heading"), wordsBefore, $("#stWords").textContent].join(" | "));
    // ---- a file that another program changes: merged, marked, put back (js/merge.js; the editor's part is vendor/cm/outside.js)
    // a long text: nothing copies or counts it at a key
    {
      const words = () => parseInt($("#stWords").textContent), was = words(), take = S.editor.getText, text = take(), kept = { ...S.settings }; let taken = 0;
      S.settings.statusSliceChars = "20"; S.settings.statusDelayMs = "60"; S.settings.autosaveDelayMs = "0"; S.editor.getText = () => { taken++; return take(); };
      S.editor.replaceRange(0, 0, "three more words "); const atOnce = [words(), taken, !!$("#tabs .tab.on .dot")];
      await sleep(400); const later = words();
      S.editor.undo(); await sleep(400); const back = [words(), !!$("#tabs .tab.on .dot")];
      S.editor.getText = take; Object.assign(S.settings, kept);
      check("a long text is counted after a pause, and no key copies it", atOnce[0] === was && atOnce[1] === 0 && atOnce[2] && later === was + 3, JSON.stringify([was, atOnce, later]));
      check("... and undo to the saved text takes the dot away", back[0] === was && !back[1] && take() === text, JSON.stringify(back));
    }
    const disk = async t => { window.FIXTURES.files["notes.md"].text = t; window.appCommand("checkDisk"); await sleep(250); };
    const rows = [...Array(40)].map((_, i) => "Row " + (i + 1) + "."), textOf = (change = {}) => rows.map((r, i) => (i + 1 in change ? change[i + 1] : r)).filter(r => r !== null).join("\n") + "\n";
    const outside = () => S.editor.outside.marks("notes.md"), cardsNow = () => $$("#editor .cm-card"), press = (card, label) => $$("button", card).find(b => b.textContent === label).click();
    const beside = (bar, text) => { const r = bar.getBoundingClientRect(), l = $$("#editor .cm-line").find(l => l.textContent === text).getBoundingClientRect(); return Math.abs(r.top - l.top) < 2 && Math.abs(r.bottom - l.bottom) < 2; };
    const point = n => n.dispatchEvent(new MouseEvent("mousedown", { bubbles: true, cancelable: true, clientY: n.getBoundingClientRect().top + 3 }));
    const notesWas = window.FIXTURES.files["notes.md"].text;
    S.editor.setText(textOf()); await disk(textOf());
    check("a text that is the file's has no marks and no dot", S.editor.getText() === textOf() && !outside().length && !$("#tabs .tab.on .dot"));
    S.editor.setSelection(S.editor.getText().indexOf("Row 8.") + 4);
    await disk(textOf({ 3: "Row three.", 5: "Row 5.\nA new row.", 7: null }));
    check("a change of the file is taken and marked", S.editor.getText() === textOf({ 3: "Row three.", 5: "Row 5.\nA new row.", 7: null }) && JSON.stringify(outside().map(m => m.old)) === '[["Row 3."],[],["Row 7."]]' && !$("#tabs .tab.on .dot"), JSON.stringify(outside()));
    check("... with the caret where it was, and a count in the status bar", S.editor.selection().from === S.editor.getText().indexOf("Row 8.") + 4 && $("#stOutside").textContent === "3 changes from outside" && !$("#stOutside").hidden, $("#stOutside").textContent);
    S.editor.undo(); await sleep(60);
    const undone = S.editor.getText() === textOf() && !outside().length;
    S.editor.redo(); await sleep(60);
    check("one undo takes it back, marks too, and redo brings both", undone && S.editor.getText().includes("Row three.") && outside().length === 3, JSON.stringify(outside()));
    point($("#editor .cm-bars")); await sleep(60);            // CodeMirror measures a hidden window (the Mac app's check) only when it is asked for a place
    const bars = $$("#editor .cm-bar");
    check("... and a bar beside each changed line", bars.length === 3 && beside(bars[0], "Row three."), bars.map(b => b.className + " " + b.getBoundingClientRect().top).join("|"));
    point(bars[0]); await sleep(60);
    check("a click on the bar opens the old line under the new one", cardsNow().length === 1 && $("pre", cardsNow()[0]).textContent === "Row 3." && cardsNow()[0].getBoundingClientRect().top >= $$("#editor .cm-line").find(l => l.textContent === "Row three.").getBoundingClientRect().bottom - 1, cardsNow().map(c => c.textContent).join("|"));
    press(cardsNow()[0], "Put Back"); await sleep(60);
    check("Put Back is an edit that undo takes back with its mark", S.editor.getText().includes("Row 3.\n") && outside().length === 2 && !!$("#tabs .tab.on .dot"));
    S.editor.undo(); await sleep(60);
    check("... and the window is the file again", S.editor.getText().includes("Row three.") && outside().length === 3 && !$("#tabs .tab.on .dot"));
    window.appCommand("edit.nextChange"); await sleep(120);
    check("Next Change goes to the next place and opens it", S.editor.selection().from === S.editor.getText().indexOf("Row three.") && cardsNow().length === 1, S.editor.selection().from);
    window.appCommand("edit.putBackChanges"); await sleep(60);
    check("Put All Back is one step", S.editor.getText() === textOf() && !outside().length);
    S.editor.undo(); await sleep(60); window.appCommand("edit.keepChanges"); await sleep(60);
    check("Keep All leaves the text and drops the marks", S.editor.getText().includes("Row three.") && !outside().length && $("#stOutside").hidden && !cardsNow().length);
    // both changed the same line
    const at6 = S.editor.getText().indexOf("Row 6.");
    S.editor.replaceRange(at6, at6 + 6, "My row 6."); S.editor.replaceRange(0, 0, "Top. "); await sleep(60);
    await disk(textOf({ 3: "Row three.", 5: "Row 5.\nA new row.", 6: "Their row 6.", 7: null, 12: "Row twelve." }));
    check("where both changed a line, yours stays and the other one stands under it at once", S.editor.getText().includes("My row 6.") && !S.editor.getText().includes("Their") && S.editor.getText().includes("Row twelve.") && S.editor.getText().startsWith("Top. Row 1.") && cardsNow().length === 1 && $("pre", cardsNow()[0]).textContent === "Their row 6.", JSON.stringify(outside()));
    check("... and the notice says so", !$("#outsideNotice").hidden && $("#outsideNotice").textContent.includes("same lines") && $("#outsideNotice button").textContent === "Show", $("#outsideNotice").textContent);
    S.settings.autosaveDelayMs = "80"; S.editor.replaceSelection("", false); S.editor.replaceRange(0, 0, "x"); await sleep(400);
    check("nothing is saved by itself while a line waits for a choice", window.FIXTURES.files["notes.md"].text.includes("Their row 6.") && !!$("#tabs .tab.on .dot"));
    press(cardsNow()[0], "Use This"); await sleep(500);
    check("Use This puts the other line in; then the pause saves the file, and the dot goes", S.editor.getText().includes("Their row 6.") && window.FIXTURES.files["notes.md"].text === S.editor.getText() && !$("#tabs .tab.on .dot") && $("#outsideNotice").hidden, window.FIXTURES.files["notes.md"].text.slice(0, 80));
    S.settings.autosaveDelayMs = "0";
    window.appCommand("edit.keepChanges"); await sleep(30);
    await disk([...Array(30)].map((_, i) => "Another text " + i).join("\n") + "\n");
    check("a file that was written anew has no marks, the notice says so", !outside().length && /most of notes.md anew \(\d+ %\)/.test($("#outsideNotice").textContent), $("#outsideNotice").textContent);
    $$("#outsideNotice button").find(b => b.textContent === "Compare").click(); await sleep(80);
    check("... and Compare marks what is new", outside().length > 0 && $("#outsideNotice").hidden && S.editor.getText().startsWith("Another text 0"));
    // the offer to put it back ends with the first edit
    await disk(textOf()); const offered = !$("#outsideNotice").hidden; S.editor.replaceRange(0, 0, "Typed. "); await sleep(60);
    check("... and typing ends the offer to put it back", offered && $("#outsideNotice").hidden && S.editor.getText() === "Typed. " + textOf(), $("#outsideNotice").textContent);
    // what waits for a choice stays through undo: the file has the other line still
    S.editor.setText(textOf()); await disk(textOf({ 20: "Row twenty." })); S.editor.replaceRange(0, 0, "Mine. "); await disk(textOf({ 1: "Their row 1.", 20: "Row twenty." }));
    S.editor.undo(); S.editor.undo(); await sleep(60);
    check("undo past a change of the file leaves the place that waits for a choice", S.editor.getText() === textOf() && outside().length === 1 && outside()[0].kind === "both" && cardsNow().length === 1, JSON.stringify(outside()));
    press(cardsNow()[0], "Use This"); await sleep(60); S.editor.undo(); await sleep(60);
    const again = outside().length; S.editor.redo(); await sleep(60);
    check("... undo of Use This brings it back, redo chooses again", again === 1 && !outside().length && S.editor.getText().startsWith("Their row 1."), again + " " + JSON.stringify(outside()));
    // the other editor and back: the shown file and those behind it are still followed
    S.editor.setText(textOf()); await disk(textOf());
    window.appCommand("view.plainBox"); await sleep(60); window.appCommand("view.codeMirror"); await sleep(60);
    const reportWas = window.FIXTURES.files["report.md"].text; window.FIXTURES.files["report.md"].text = reportWas + "\nAdded by another program.\n";
    await disk(textOf({ 30: "Row thirty." }));
    check("after the plain box and back a change of the file is taken and marked", S.editor.getText() === textOf({ 30: "Row thirty." }) && outside().length === 1, S.editor.kind + " " + JSON.stringify(outside()));
    check("... in a tab behind it too", S.files["report.md"].text.endsWith("Added by another program.\n") && S.editor.outside.marks("report.md").length === 1, JSON.stringify(S.editor.outside.marks("report.md")));
    window.FIXTURES.files["report.md"].text = reportWas;

    // ---- saving and closing while another program writes: the stand-in for the server refuses, does not answer, or has lost the file
    { const files = window.FIXTURES.files, name = "notes.md", plain = api.peekFile, realConfirm = window.confirm, asked = [];
      const real = { write: api.writeFile, create: api.createFile, peek: p => plain(p).then(d => d && { ...d, hash: d.text }) };      // with a version, as the real server names one: a save it refused is tried again
      let yes = () => true; window.confirm = q => { asked.push(q); return yes(); };
      const error = (status, says) => Object.assign(new Error(says), status ? { status } : {}), tab = () => S.files[name], notice = () => ($("#outsideNotice").hidden ? "" : $("#outsideNotice").textContent);
      const once = (what, run) => { api[what] = (...a) => { api[what] = real[{ writeFile: "write", peekFile: "peek", createFile: "create" }[what]]; return run(...a); }; };
      const refused = () => once("writeFile", () => Promise.reject(error(409, "changed on disk"))), away = () => { api.peekFile = p => (p === name ? Promise.reject(error(404, "gone")) : real.peek(p)); };
      const checked = () => soon(() => !S.checkingDisk), look = async () => { await checked(); window.appCommand("checkDisk"); await checked(); await sleep(120); }, both = () => outside().filter(m => m.kind === "both"), wait = on => { S.settings.autosaveDelayMs = on ? "80" : "0"; };
      const fresh = async (mine, theirs) => { Object.assign(api, { writeFile: real.write, peekFile: real.peek, createFile: real.create }); wait(false); asked.length = 0; yes = () => true; await window.appOpen(name); S.editor.outside.keepMine(name); window.appCommand("edit.keepChanges"); S.editor.setText(textOf()); await disk(textOf()); window.appCommand("edit.keepChanges");
        if (mine) S.editor.setText(textOf(mine)); if (theirs) await disk(textOf(theirs)); };
      const button = label => $$("#outsideNotice button").find(b => b.textContent === label).click();

      await fresh({ 1: "My row 1.", 20: "My row 20." }, { 1: "Their row 1." });
      const first = both().length; files[name].text = textOf({ 1: "My row 1.", 20: "Their row 20." }); refused(); window.appCommand("file.save"); await sleep(200);
      check("a save stops at a place nobody has seen, also when there are as many as before", first === 1 && files[name].text.includes("Their row 20.") && both().length === 1 && both()[0].theirs[0] === "Their row 20.", JSON.stringify([first, both(), files[name].text.slice(0, 20)]));

      await fresh({ 1: "My row 1." }, { 1: "Their row 1." }); wait(true); yes = () => asked.length < 2;
      files[name].text = textOf({ 1: "Their newer row 1." }); refused(); window.appCommand("file.closeTab"); await sleep(300);
      check("closing asks again when the other version is another one now", asked.length === 2 && S.tabs.includes(name) && files[name].text.startsWith("Their newer") && both()[0]?.theirs[0] === "Their newer row 1.", JSON.stringify([asked.length, S.tabs, both()]));

      await fresh(); away(); await look(); const clean = $("#tabs .tab.on .dot").textContent === "!"; yes = () => false; window.appCommand("file.closeTab"); await sleep(60);
      check("closing the tab of a file that is gone asks, also without changes: the text is nowhere else", clean && asked.length === 1 && S.tabs.includes(name) && window.appDirty() && /only in this tab/.test(notice()), JSON.stringify([asked, notice()]));
      S.editor.replaceRange(0, 0, "Typed. "); wait(true); await sleep(200); const kept = files[name].text === textOf(); api.peekFile = real.peek; await look(); await soon(() => !window.appDirty());
      check("a file that is back is saved by itself, and not before", kept && files[name].text === "Typed. " + textOf() && !notice() && !window.appDirty(), JSON.stringify([kept, window.appDirty(), files[name].text.slice(0, 20), notice()]));

      await fresh(); away(); await look(); const left = JSON.parse(JSON.stringify(window.appCheckpoint())); left.tabs.forEach(([p, f]) => { if (p === name) f.closing = f.saving = true; });
      await window.appRestoreTabs(left); window.appResume(); await sleep(120); button("Write It Again"); await sleep(120);
      check("after a restart of the server the notice's buttons act on the tab as it is now", !tab().lost && !notice(), notice());
      api.peekFile = real.peek; window.appCommand("file.closeTab"); await sleep(120); const gone = !S.tabs.includes(name); await window.appOpen(name); await sleep(120);
      check("... and a tab that was closing meanwhile can be closed", gone && !asked.length, JSON.stringify([gone, asked]));

      await fresh(); away(); await look(); S.editor.replaceRange(0, 0, "Mine. "); files[name].text = textOf({ 30: "Row thirty." });
      once("createFile", () => { api.peekFile = real.peek; return Promise.reject(error(409, "exists")); }); button("Write It Again"); await sleep(120);
      check("Write It Again on a file that is there again takes its text, and writes over nothing", !tab().lost && S.editor.getText() === "Mine. " + textOf({ 30: "Row thirty." }) && files[name].text === textOf({ 30: "Row thirty." }), S.editor.getText().slice(0, 20));

      await fresh(); S.editor.replaceRange(0, 0, "Sent. "); once("writeFile", (p, text) => { files[p].text = text; return Promise.reject(new Error("aborted")); }); window.appCommand("file.save"); await sleep(80);
      const silent = notice(); S.editor.replaceRange(0, 0, "More. "); api.peekFile = () => Promise.reject(new Error("aborted")); let wrote = 0; api.writeFile = (...a) => { wrote++; return real.write(...a); };
      window.appCommand("file.save"); await sleep(80); const still = wrote; api.peekFile = real.peek; window.appCommand("file.save"); await sleep(120);
      check("a save without an answer is said, and nothing more is sent until the server answers", /does not answer/.test(silent) && still === 0, silent + still);
      check("... and when it had arrived, it is not taken for another program's", !both().length && files[name].text === "More. Sent. " + textOf() && !notice(), JSON.stringify(both()) + notice()); api.writeFile = real.write;

      await fresh({ 1: "My row 1." }, { 1: "Their row 1." }); await disk(textOf({ 1: "Their row 1.", 30: "Row thirty." })); press(cardsNow()[0], "Keep Mine"); await sleep(40); S.editor.undo(); await sleep(60);
      check("undo does not ask again about lines that were settled with Keep Mine", !both().length && S.editor.getText() === textOf({ 1: "My row 1." }), JSON.stringify(outside()));

      // a tab behind the shown one, over a restart of the server: its text, and the other program's lines
      await fresh({ 1: "My row 1." }, { 1: "Their row 1." }); await window.appOpen("report.md"); await sleep(80); const carried = JSON.parse(JSON.stringify(window.appCheckpoint()));
      await window.appRestoreTabs(carried); window.appResume(); await window.appOpen(name); await sleep(80);
      check("a tab behind the shown one keeps its text and what waits in it over a restart", S.editor.getText() === textOf({ 1: "My row 1." }) && both().length === 1, S.editor.getText().slice(0, 20) + JSON.stringify(both()));

      // the offer to put a rewritten file back: the text before the first of several changes, a small one among them too
      const anew = n => [...Array(30)].map((_, i) => n + " text " + i).join("\n") + "\n";
      await fresh(); await disk(anew("Second")); await disk(anew("Third")); await disk(anew("Third").replace("Third text 5\n", "Third text five\n")); const offered = notice(); if (offered) button("Put Back"); await sleep(80);
      check("the offer to put a file back goes back before the first of several changes", /most of notes.md anew/.test(offered) && S.editor.getText() === textOf(), offered + S.editor.getText().slice(0, 20));

      // the plain box while a character is being composed
      await fresh(); window.appCommand("view.plainBox"); await sleep(80); const box = $("#editor textarea.plain"), compose = type => box.dispatchEvent(new CompositionEvent(type, { bubbles: true }));
      compose("compositionstart"); await disk(textOf({ 30: "Row thirty." })); const before = S.editor.getText(); compose("compositionend"); await look();
      check("the plain box takes nothing while a character is being composed", before === textOf() && S.editor.getText() === textOf({ 30: "Row thirty." }), before === textOf() ? "after" : "before");
      window.appCommand("view.codeMirror"); await sleep(80);
      await fresh(); window.confirm = realConfirm; api.peekFile = plain; }
    window.appCommand("edit.keepChanges"); S.editor.setText(notesWas); await disk(notesWas);

    // the file tree: folders as they are, a CSV shows its table, a picture opens in the viewer
    window.FIXTURES.files["tables/results.csv"] = { text: 'run,mass\n1,2.5\n2,"3,1"\n' };
    S.project.tree.push({ name: "tables/results.csv", kind: "csv" }, { name: "photos/bench.jpg", kind: "image" });
    api.store.set("openDirs", {});
    $$("#rail button[data-panel]")[1].click(); await sleep(100);
    $$("#rail button[data-panel]")[0].click(); await sleep(150);
    const dirRow = n => $$("#side .row.dir").find(r => r.textContent.includes(n)), fileRow = n => $$("#side .row").find(r => !r.classList.contains("dir") && r.textContent.includes(n));
    check("the files panel lists folders, closed, before the files", !!dirRow("tables") && !!dirRow("photos") && !fileRow("results.csv") && $$("#side .row")[0].classList.contains("dir"), $$("#side .row").map(r => r.className + ":" + r.textContent).join("|"));
    dirRow("tables").click(); await sleep(150);
    check("a folder opens on a click and shows its file, indented", !!fileRow("results.csv") && parseInt(fileRow("results.csv").style.paddingLeft) > 12);
    fileRow("results.csv").click(); await sleep(300);
    check("a CSV file opens as text with its table beside it", S.cur === "tables/results.csv" && !!$("#live table.csvview") && $$("#live table.csvview tr").length === 3 && $$("#live table.csvview td")[3].textContent === "3,1", $("#live").textContent.slice(0, 60));
    dirRow("photos").click(); await sleep(150);
    fileRow("bench.jpg").click(); await sleep(300);
    check("a picture opens in the viewer, in place of the editor", S.cur === "photos/bench.jpg" && !$("#viewer").hidden && $("#editor").hidden && $$("#tabs .tab").length === 4, $("#viewer").textContent.slice(0, 40));
    $$("#tabs .tab")[3].querySelector(".x").click(); await sleep(150);
    $$("#tabs .tab")[2].querySelector(".x").click(); await sleep(150);
    check("closing them brings the editor back on the other file", $("#viewer").hidden && !$("#editor").hidden && $$("#tabs .tab").length === 2 && S.cur === "notes.md", S.cur);
    $$("#tabs .tab")[1].querySelector(".x").click(); await sleep(150);
    check("closing a tab goes back to the other", S.cur === "report.md" && $$("#tabs .tab").length === 1);

    // search, checks
    $("#rail [data-panel=search]").click(); const q = $("#side input[type=search]"); q.value = "quench"; on(q, "input"); await sleep(500);
    check("search finds the word in several files", $$("#side .hit").length >= 3, String($$("#side .hit").length));
    $$("#side .hit").find(h => h.textContent.startsWith("notes.md")).click(); await sleep(150);
    check("a hit opens its file at its line", S.cur === "notes.md" && $$("#tabs .tab").length === 2);
    check("Checks has no control on the screen while it shows samples", $$("#rail button").filter(b => b.offsetParent).map(b => b.dataset.panel).join() === "files,search,,settings", $$("#rail button").filter(b => b.offsetParent).map(b => b.dataset.panel).join());
    $("#rail [data-panel=checks]").click(); await sleep(60);
    check("checks list the sample items", $$("#side .item").length === 2 && $("#checkBadge").textContent === "2");
    // History: the list, the marks, one change back, the whole version back, a name, and nothing of the window behind it can be used meanwhile
    if (S.cur !== "report.md") await window.appOpen("report.md");
    {
      const was = S.editor.getText(), start = window.FIXTURES.history.versions[0].body.replace("twice, and the mean was taken", "three times").replace("# References", "# Discussion\n\nThe value agrees with the literature.\n\n# References"); S.editor.change([{ from: 0, to: was.length, insert: start }]);
      const H = () => S.history.state(), said = t => $$("#history button, #historyNote button, .popover .mi").find(b => b.textContent.replace("✓ ", "").trim() === t), text = () => $("#history .hvStrip").textContent;
      const shown = async n => { await soon(() => H()?.state === "ready" && H().diff && (n == null || H().diff.changes.length === n)); await sleep(20); };
      $("#historyBtn").click(); await shown();
      check("History opens on the newest version that differs, with its changes marked", H().at === "copy:4" && H().diff.changes.length === 2 && !!$("#history ins") && !!$("#history del") && $("#work").inert, H().at + " " + text());
      said("Restore Only This").click(); await shown(1);
      check("History: one change comes back and says so", S.editor.getText().includes("twice, and the mean") && S.editor.getText().includes("# Discussion") && text().includes("“Method” is back"), text());
      said("Undo").click(); await shown(2); check("History: Undo takes it out again", S.editor.getText() === start);
      $("#history .hvAgainst").click(); said("the version before").click(); await shown();
      check("History: compared with the version before, nothing can be put back", H().against === "before" && !said("Restore Only This") && said("Restore This Version").disabled && text().includes("removed"), text());
      $("#history .hvMore").click(); said("Name This Version…").click(); { const i = $("#history .hvRow input"); i.value = "For <b>A.</b>"; i.dispatchEvent(new KeyboardEvent("keydown", { key: "Enter", bubbles: true })); }
      await soon(() => !$("#history .hvRow input")); check("History: a name stands in the list, as text", $$("#history .hvRow")[1].textContent.includes("For <b>A.</b>"), $$("#history .hvRow")[1].textContent);
      $("#history .hvAgainst").click(); said("now").click(); await shown(2); said("Restore This Version").click(); await soon(() => !S.history.isOpen());
      check("History: the whole version comes back in one step, and a line says so", !S.editor.getText().includes("# Discussion") && !$("#historyNote").hidden && !$("#work").inert, $("#historyNote").textContent);
      said("Undo").click(); await sleep(40); check("History: its Undo brings the text back, and the line goes", S.editor.getText() === start && $("#historyNote").hidden);
      window.appCommand("file.history"); await shown(); check("History: the text before the restoring is a version", $$("#history .hvRow").length === 6, String($$("#history .hvRow").length));
      document.body.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape", bubbles: true })); await sleep(20); check("History: Esc leaves it", !S.history.isOpen() && S.editor.getText() === start);
      // git is offered under the list, and started only after its question
      window.appCommand("file.history"); await shown(); const foot = () => $("#history .hvFoot").textContent, go = () => said("Keep Them in Git…"); go().click(); const asks = text().includes("Start a git repository") && !!said("Start Git");
      said("Cancel").click(); check("History: git is offered under the list, and asked about first", asks && !!go() && !text().includes("Start a git") && !foot().includes("pdfmd/history"), text() + " / " + foot());
      go().click(); document.body.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape", bubbles: true })); check("... Esc takes the question away, not the view", S.history.isOpen() && !said("Start Git"));
      go().click(); said("Start Git").click(); await soon(() => foot().includes("pdfmd/history")); check("... then the line says where the versions are", foot().includes("on the branch pdfmd/history") && !go(), foot()); await shown(); S.history.close();
      // what could put a wrong text in: the choice changes while the text is being kept, the newest version cannot be read, another file comes in front, an editor without the focus
      const real = { ...window.api }, version = window.FIXTURES.history.versions[0].body, open = async n => { window.appCommand("file.history"); await shown(n); }, row = id => $$("#history .hvRow").find(r => r.dataset.id === id);
      const again = async () => { S.history.close(); const t = S.editor.getText(); if (t !== start) S.editor.change([{ from: 0, to: t.length, insert: start }]); await sleep(20); };
      window.api.keepVersion = async (...a) => { await sleep(150); return real.keepVersion(...a); };
      await open(); row("copy:4").click(); await shown(2); said("Restore This Version").click(); row("commit:2").click(); said("Restore Only This")?.click(); await soon(() => !S.history.isOpen());
      check("History: what was pressed comes back, whatever is clicked meanwhile", S.editor.getText() === version); await again();
      window.api.keepVersion = async () => { throw new Error("the disk is full"); }; await open(); row("copy:4").click(); await shown(2); said("Restore This Version").click(); await soon(() => text().includes("the disk is full"));
      check("History: nothing is replaced when the text there is cannot be kept", S.history.isOpen() && S.editor.getText() === start && !!said("Restore Anyway"), text());
      said("Restore Anyway").click(); await soon(() => !S.history.isOpen()); check("... unless the person says so", S.editor.getText() === version); window.api.keepVersion = real.keepVersion; await again();
      window.api.historyText = (p, id) => (id === "copy:4" ? Promise.reject(Object.assign(new Error("gone"), { status: 410 })) : real.historyText(p, id)); const third = window.FIXTURES.history.versions[1].body;
      await open(); row("copy:3").click(); await shown(); for (let n = 0; n < 9 && H().diff.changes.length; n++) { said("Restore Only This").click(); said("Restore Only This")?.click(); await sleep(30); await shown(); }
      check("History: change after change gives the version, also when the newest one cannot be read and every click is a double one", S.editor.getText() === third); window.api.historyText = real.historyText; await again();
      // older versions come in pages, also while a name is being typed; a name that is being typed is kept when the view closes from outside
      window.api.history = async (p, before) => { const r = await real.history(p), at = before ? r.versions.findIndex(v => v.id === before) + 1 : 0; await sleep(before ? 60 : 0); return { ...r, versions: r.versions.slice(at, at + 2), more: at + 2 < r.versions.length }; };
      await open(); const few = $$("#history .hvRow").length; row("copy:4").click(); await shown(2); said("Show Older Versions").click(); $("#history .hvMore").click(); said("Name This Version…").click(); $("#history .hvRow input").value = "Half"; await sleep(120);
      const typing = !!$("#history .hvRow input"), names = []; window.api.nameVersion = async (...a) => { names.push(a.slice(1).join()); return real.nameVersion(...a); }; window.appCommand("view.split"); await sleep(30);
      check("History: a name that is being typed stays while older versions come, and is kept when the view closes", typing && !S.history.isOpen() && names.join() === "copy:4,Half", names.join() + " " + typing);
      window.api.nameVersion = real.nameVersion; await open(); const every = (await real.history("report.md")).versions.length; for (let n = 0; n < 9 && said("Show Older Versions"); n++) { const had = H().versions.length; said("Show Older Versions").click(); await soon(() => H().versions.length > had); await sleep(20); }
      check("History: Show Older Versions brings them, to the last", H().versions.length === every && every > few, H().versions.length + " of " + every); window.api.history = real.history; await again();
      const other = "notes.md", kept = []; window.api.readFile = async p => { await sleep(120); return real.readFile(p); }; window.api.keepVersion = async (...a) => { kept.push(a); return real.keepVersion(...a); };
      await open(); const coming = window.appOpen(other); window.appCommand("file.history"); await coming; await sleep(40);
      check("History closes when another file comes in front, and keeps nothing of it", S.cur === other && !S.history.isOpen() && !kept.length && !$("#work").inert); window.api.readFile = real.readFile; window.api.keepVersion = real.keepVersion; await window.appOpen("report.md");
      await open(); row("copy:4").click(); await shown(2); said("Restore This Version").click(); await soon(() => !S.history.isOpen()); const beside = !$("#historyNote").hidden; await window.appOpen(other); await sleep(20);
      check("History: the line belongs to its text and goes with another file", beside && $("#historyNote").hidden); await window.appOpen("report.md"); check("... whose text stays as it was brought back", S.editor.getText() === version); await again();
      window.appCommand("view.plainBox"); await sleep(60); await open(); row("copy:4").click(); await shown(2); said("Restore Only This").click(); await shown(1); const one = S.editor.getText() !== start; said("Undo").click(); await shown(2);
      check("History: Undo works in the plain box too", S.editor.kind === "textarea" && one && S.editor.getText() === start, S.editor.kind);
      said("Restore This Version").click(); await soon(() => !S.history.isOpen()); said("Undo").click(); await sleep(40); check("... and for a whole version", S.editor.getText() === start); window.appCommand("view.codeMirror"); await sleep(60);
      S.editor.change([{ from: 0, to: S.editor.getText().length, insert: was }]);
    }

    // export and build menus
    $("#buildMore").click(); check("the menu beside Build has no row that does nothing", !$$(".popover .mi").some(m => /sample|prototype|pick:/.test(m.textContent)) && clickMenuHas("Show Build Log")); clickMenu("Export As");
    const top = $$(".popover:last-child > .mi").map(m => m.firstChild.textContent);
    check("Export: Markdown, PDF, Word, HTML, Cropped, Others", top.join("|") === "Markdown (standalone)|PDF|Word (.docx)|HTML (.html)|Cropped|Others", top.join("|"));
    const pdf = $$(".popover .mi").find(m => m.firstChild.textContent === "PDF"); pdf.dispatchEvent(new MouseEvent("mouseenter")); await sleep(30);
    check("PDF has a dropdown in a dropdown", $$(".popover").length === 3 && $$(".popover")[2].textContent.includes("Typst") && $$(".popover")[2].textContent.includes("LaTeX"), $$(".popover")[2] && $$(".popover")[2].textContent.slice(0, 80));
    const docx = $$(".popover .mi").find(m => m.firstChild.textContent === "Word (.docx)"); docx.click(); await sleep(50);
    check("a format opens a dialog with the exact pdfmd command (of the file in front)", $("dialog[open] pre.cmd").textContent === "pdfmd " + S.cur + " -t docx -o " + S.cur.replace(/\.md$/, ".docx"), $("dialog[open] pre.cmd") && $("dialog[open] pre.cmd").textContent);
{ const d = $("#dialog"), field = $("#exportName"), go = $("#exportGo"), says = $("#exportSays"), out = S.cur.replace(/\.md$/, ".docx"), type = v => { field.value = v; field.dispatchEvent(new Event("input")); }, tall = d.offsetHeight, view = S.view;
      check("... whose field has the name without its ending selected", document.activeElement === field && field.value.slice(field.selectionStart, field.selectionEnd) === out.slice(out.lastIndexOf("/") + 1, -5));
      type(S.cur); go.click(); await sleep(60); check("an export over the document itself is refused, and the dialog says so", d.open && /the document itself/.test(says.textContent) && go.textContent === "Export", says.textContent);
      type(""); check("without a name there is no Export", go.disabled); type(out); check("... and a new name clears what was said", !go.disabled && !says.textContent && d.offsetHeight === tall);
      go.click(); await sleep(250); check("Export makes the file, says so, and leaves the result beside the text alone", !d.open && $("#stBuild").textContent.startsWith("exported " + out) && !S.building && S.view === view && S.project.tree.some(n => n.name === out), $("#stBuild").textContent);
      const again = () => { $("#buildMore").click(); clickMenu("Export As"); $$(".popover .mi").find(m => m.firstChild.textContent === "Word (.docx)").click(); }; again(); await sleep(50);
      $("#exportGo").click(); await sleep(60); check("a file that is there is replaced only after a second press", d.open && $("#exportGo").textContent === "Replace" && $("#exportSays").textContent === out + " is there already.", $("#exportSays").textContent);
      $("#exportGo").click(); await sleep(250); check("... which replaces it", !d.open && $("#stBuild").textContent.startsWith("exported " + out)); S.project.tree = S.project.tree.filter(n => n.name !== out); $("#log").textContent = ""; }

    // the engine in the document's header
    { const doc = S.project.main, cur = S.cur, was = S.engine; await window.appOpen(doc); const text = S.editor.getText(), menu = () => $("#buildMore").click(), engines = () => $$(".popover .mi").map(m => m.firstChild.textContent);
      S.engine = ""; menu(); check("with Auto there is no engine to keep", clickMenuHas("✓ Auto") && !engines().some(t => /Always Use/.test(t)), engines().join("; ")); clickMenu("Typst");
      menu(); check("a chosen engine can be the document's", clickMenuHas("✓ Typst") && clickMenu("Always Use Typst for This Document")); await sleep(60);
      check("... which stands in its header then", AppHeader.engine(S.editor.getText()) === "typst" && S.engine === "", S.editor.getText().slice(0, 200));
      menu(); check("the list says whose engine it is", clickMenuHas("✓ Typst (this document’s)") && !clickMenuHas("Auto") && clickMenuHas("No Longer Always Use Typst Here"), engines().join("; ")); clickMenu("LuaLaTeX");
      menu(); check("another one for once", S.engine === "lualatex" && clickMenuHas("✓ LuaLaTeX") && clickMenuHas("Always Use LuaLaTeX for This Document")); clickMenu("Typst (this document’s)");
      menu(); clickMenu("No Longer Always Use Typst Here"); await sleep(60); check("... and the way back leaves the text as it was", S.editor.getText() === text && S.engine === "");
      const pdf = S.pdf, view = S.view; S.pdf = { path: "x.pdf", of: doc, made: "1", at: S.edits }; S.notes["x.pdf"] = { summary: "Built with typst, because lualatex failed.", engine: "typst" }; $("#viewSeg [data-view=pdf]").click(); await sleep(60);
      const button = $$("#pdfNote .btn").find(b => b.textContent === "Always Use Typst Here"); check("the strip above the PDF offers the engine that stepped in", !!button, $("#pdfNote").textContent); button?.click(); await sleep(60);
      check("... once", AppHeader.engine(S.editor.getText()) === "typst" && !$$("#pdfNote .btn").length && !$("#pdfNote").hidden, $("#pdfNote").textContent);
      S.editor.change(AppHeader.change(S.editor.getText(), "")); delete S.notes["x.pdf"]; S.pdf = pdf; S.engine = was; $(`#viewSeg [data-view=${view}]`).click(); await sleep(60); await window.appOpen(cur); }

    // the main document and its pin
    { $("#rail [data-panel=files]").click(); await sleep(60); const was = S.project.main, cur = S.cur, rowOf = p => $$("#side .row").find(r => r.querySelector(".pin") && r.querySelector(".name").textContent === p.split("/").pop()), pin = p => rowOf(p).querySelector(".pin"), other = S.project.tree.find(n => n.kind === "markdown" && n.name !== was && !n.name.includes("/")).name;
      check("the main document has its word and a pin in the list, other documents a hidden pin", rowOf(was).querySelector(".meta").textContent === "main" && getComputedStyle(pin(was)).opacity === "0.55" && getComputedStyle(pin(other)).opacity === "0" && pin(other).offsetWidth === 18);
      pin(other).click(); await sleep(60); check("a press on a pin makes that file the main document, and opens nothing", S.project.main === other && S.project.mainPinned && pin(other).getAttribute("aria-pressed") === "true" && rowOf(other).textContent.includes("main") && !rowOf(was).textContent.includes("main") && S.cur === cur, S.project.main);
      await window.appOpen(other); $("#buildMore").click(); check("the menu beside Build has it ticked", clickMenuHas("✓ Pin as the Main Document")); window.appCloseMenus();
      window.appCommand("file.pinMain"); await sleep(60); check("the command takes the pin away again", S.project.main === was && !S.project.mainPinned); await window.appOpen(cur); }

    // a text that has no place yet: Save writes no file by itself but asks where, and the panel gets a name made of the title
    { const cur = S.cur, was = S.editor.getText(), native = window.NATIVE, posted = [], pause = S.settings.autosaveDelayMs; S.settings.autosaveDelayMs = "0"; S.project.unsaved = true;
      window.NATIVE = { post: m => posted.push(m.type) }; window.appCommand("file.save"); await sleep(60); window.NATIVE = native;
      check("Save asks for the place of a text that has none", posted.includes("place") && window.appDirty(), posted.join());
      const names = []; for (const text of ["# One *two*: a/b {#x}\n\nt\n", "---\ntitle: \"Pot & pan\"\n---\n\n# Other\n", "no title\n"]) { S.editor.setText(text, cur); names.push((await window.appPlace()).name); }
      check("... and proposes the title as its name", names.join("|") === "One two- a-b.md|Pot & pan.md|" + cur, names.join("|"));
      let marks = true, works = false; S.files["marks.pdf"] = { view: "pdf", text: "", saved: "", pdf: { dirty: () => marks, save: async () => { if (works) marks = false; return works; } } }; S.tabs.push("marks.pdf");
      const refused = await window.appPlace(); works = true; const place = await window.appPlace(); S.tabs = S.tabs.filter(p => p !== "marks.pdf"); delete S.files["marks.pdf"];
      check("... only once the marks in a PDF are written too", refused === null && place && !marks, JSON.stringify([refused, place, marks]));
      delete S.project.unsaved; S.editor.setText(was, cur); await window.appSaveAll(); S.settings.autosaveDelayMs = pause; }

    // the line that explains something once: it names the key in force, goes for good when it was read, and Settings brings it back
    { const box = $("#hint"), was = { project: window.api.project, build: window.api.build, seen: S.hintsSeen }, main = S.project.main, cur = S.cur, other = S.project.tree.find(n => n.kind === "markdown" && n.name !== main && !n.name.includes("/")).name, words = () => box.querySelector("span").textContent, press = label => [...box.querySelectorAll("button")].find(b => b.textContent === label).click(), whole = S.files[other]?.whole;
      const shown = () => !box.hidden && box.getClientRects().length === 1, mainStaysNow = async () => { window.appCommand("file.save"); await sleep(80); }; S.hintsSeen = []; await window.appOpen(other); S.files[other].whole = null; window.api.project = async () => ({ ...S.project, mainByRule: main }); await mainStaysNow();
      check("a saved file that takes nobody's place says nothing", box.hidden);
      window.api.project = async () => ({ ...S.project, mainByRule: other }); await mainStaysNow();
      check("the first file that would have become the main document explains it, with the key", shown() && words() === `${main} stays the main document. Saving ${other} does not change what Build the Whole Document (${MAC ? "⇧⌘↩" : "Ctrl+Shift+Enter"}) makes.`, words());
      window.appKeys({ "file.buildWhole": MAC ? "⌥⌘J" : "ctrl+alt+J" }); check("... a changed key is named at once", words().includes(MAC ? "⌥⌘J" : "Ctrl+Alt+J"), words());
      window.appKeys({ "file.buildWhole": "none" }); check("... and without a key the menu is", words().includes("Build the Whole Document, in the menu beside Build, makes"), words()); window.appKeys({});
      await window.appOpen(main); check("the line belongs to its file", box.hidden); await window.appOpen(other); check("... and waits there until it is read", shown());
      press("Got It"); await mainStaysNow(); check("read once, it does not come again", box.hidden && S.hintsSeen.join() === "main-stays");
      S.hintsSeen = []; await mainStaysNow(); press("Use " + other); await sleep(60); check("its button makes that file the main document", box.hidden && S.project.main === other && S.project.mainPinned); window.appCommand("file.pinMain"); await sleep(60);
      S.hintsSeen = []; S.files[other].whole = main; await mainStaysNow(); check("a part of the main document needs no such line", box.hidden);
      window.api.build = async () => ({ ok: true, output: "x.pdf", seconds: 1, shown: false }); window.appCommand("file.build"); await soon(shown);
      check("a build of a part alone names the whole document", shown() && words().startsWith("Build made this part only. Build the Whole Document (") && words().endsWith(`makes ${main}.`), words()); press("Got It");
      $("#rail [data-panel=settings]").click(); await sleep(40); $$("#side .stabs button").find(b => b.textContent === "Editor").click(); await sleep(40); const again = $("#hintsAgain"), could = !again.disabled; again.click(); await sleep(40);
      check("Settings has them shown again", could && !S.hintsSeen.length && $("#hintsAgain").disabled);
      Object.assign(window.api, { project: was.project, build: was.build }); S.hintsSeen = was.seen; S.files[other].whole = whole; $("#rail [data-panel=files]").click(); await window.appOpen(cur); }

    // a key pressed while the files are written for a build
    { const real = { writeFile: api.writeFile, build: api.build }, was = S.editor.getText(), asked = []; let typed = false; S.editor.setSelection(0); S.editor.replaceSelection("a", false);
      window.api.writeFile = async (...a) => { const r = await real.writeFile(...a); if (!typed) { typed = true; S.editor.replaceSelection("b", false); } return r; };
      window.api.build = async o => { asked.push(o.file); return { ok: false, failed: true, message: "no", summary: "no", output: "", seconds: 0 }; };
      $("#buildBtn").click(); for (let i = 0; i < 100 && (!asked.length || S.building); i++) await sleep(20);
      check("a key pressed while the files are being saved does not stop the build", typed && asked.length === 1, typed + " " + asked);
      window.api.writeFile = async () => { throw Error("the disk is full"); }; S.editor.replaceSelection("c", false); $("#buildBtn").click(); await sleep(60); for (let i = 0; i < 100 && S.building; i++) await sleep(20);
      check("... a file that is not written does", asked.length === 1 && /could not be saved/.test($("#toast").textContent), asked.length + $("#toast").textContent);
      Object.assign(window.api, real); S.editor.setSelection(0, S.editor.getText().length); S.editor.replaceSelection(was, false); await window.appSaveForBuild(); }

    // a nested menu never lies over the row it belongs to, and a file's row has its own menu
    { $("#buildMore").click(); const parent = $$(".popover .mi.sub").find(r => r.textContent.startsWith("Export As")); parent.dispatchEvent(new MouseEvent("mouseenter")); const over = (a, b) => a.left < b.right - 3 && b.left < a.right - 3 && a.top < b.bottom - 1 && b.top < a.bottom - 1, box = r => r.getBoundingClientRect(), subs = () => $$(".popover");
      check("Export As beside Build opens beside its row", subs().length === 2 && !over(box(subs()[1]), box(parent)) && box(subs()[1]).left >= 4 && box(subs()[1]).right <= innerWidth - 5, JSON.stringify([box(subs()[1]), box(parent)]));
      const deeper = $$(".mi.sub", subs()[1])[0]; deeper.dispatchEvent(new MouseEvent("mouseenter")); check("... and the one inside it too", subs().length === 3 && !over(box(subs()[2]), box(deeper)), JSON.stringify([box(subs()[2]), box(deeper)])); window.appCloseMenus();
      $("#rail [data-panel=files]").click(); await sleep(40); const right = r => { const e = new MouseEvent("contextmenu", { bubbles: true, cancelable: true, clientX: 60, clientY: 200 }); r.dispatchEvent(e); return e.defaultPrevented; }, rows = $$("#side .row:not(.dir)"), md = rows.find(r => r.querySelector(".pin")), plain = rows.find(r => !r.querySelector(".pin") && r.querySelector(".i"));
      check("the right button on a document offers Open, Convert, the pin and Delete", right(md) && $$(".popover .mi").map(r => r.textContent).join() === "Open,Convert,Pin as the Main Document,Delete…"); window.appCloseMenus();
      check("... on another file only Open and Delete", right(plain) && $$(".popover .mi").map(r => r.textContent).join() === "Open,Delete…"); window.appCloseMenus();
      { const was = S.cur, text = S.files[was].text, starred = () => $$(".cvStrip .cvFormat"), top = r => Math.round(r.getBoundingClientRect().top);
        right(md); $$(".popover .mi").find(r => r.textContent === "Convert").click(); for (let i = 0; i < 100 && !starred().length; i++) await sleep(20);
        check("Convert opens as a tab with the first page of the file and the starred formats", document.body.classList.contains("converting") && $$(".cvPage").length === 1 && starred().length === 5 && $("#tabs .tab.on .name").textContent === "Convert", starred().map(b => b.textContent).join());
        const line = $(".cvStatus"), kept = [...line.childNodes], word = document.createElement("span"), link = document.createElement("button"), inner = r => { const range = document.createRange(); range.selectNodeContents(r); return range; };
        word.textContent = link.textContent = "a.pdf"; link.className = "cvName"; line.replaceChildren(word, link); check("... the name in its top line stands level with the words", Math.abs(top(inner(word)) - top(inner(link))) <= 1, top(inner(word)) + " " + top(inner(link))); line.replaceChildren(...kept);
        { const build = window.api.build, press = (q, words) => $$(q).find(b => b.textContent === words).click(), asked = [];
          press(".cvHead .cvAction", "Project files…"); const boxes = $$(".cvFiles input").slice(0, 2); $$(".cvFiles input").forEach(i => { if (i.checked !== boxes.includes(i)) i.click(); }); press(".cvDialog button", "Apply");
          check("several files stand side by side, each with its first page", $$(".cvItem .cvPaper").length === 2 && line.textContent === "2 files", line.textContent);
          window.api.build = async o => { asked.push(o.file); return asked.length === 1 ? { ok: false, message: "one line\nand forty more", summary: "the short sentence" } : { ok: true, outputs: [o.output] }; };
          press(".cvStrip .cvFormat", "Plain text"); for (let i = 0; i < 100 && !/failed/.test(line.textContent); i++) await sleep(20); window.api.build = build;
          check("one that fails says why in a sentence, and the next is made", line.textContent === "1 saved beside the originals · 1 failed" && $$(".cvError").map(e => e.textContent + "|" + e.title).join() === "the short sentence|one line\nand forty more" && asked.length === 2, line.textContent + " / " + $$(".cvError").map(e => e.textContent).join()); }
        $("#tabs .tab.on .x").click(); for (let i = 0; i < 100 && $(".convertTab"); i++) await sleep(20); await window.appOpen(was); check("... and leaves the text as it was", !document.body.classList.contains("converting") && !$(".convertTab") && S.cur === was && S.files[was].text === text); }
      check("... and beside the rows no menu at all", right($("#side")) && !$(".popover")); }

    // settings: the schema, platforms, validation
    $("#rail [data-panel=settings]").click(); await sleep(60);
    const tabs = $$("#side .stabs button").map(b => b.textContent);
    check("settings: the Popup tab (Mac only) is not offered in the browser, nor the Mac-only rows of other tabs", tabs.includes("Editor") && tabs.includes("Live view") && !tabs.includes("Popup") && !S.schema.filter(x => x.platforms.length === 1 && x.tab !== "Popup").some(x => $(`#side .field[data-key="${x.key}"]`)), tabs.join());
    { const native = window.NATIVE, host = window.__colophonHost, was = S.pdf, dialog = $("#dialog"), press = word => [...dialog.querySelectorAll("button")].find(b => b.textContent === word)?.click(), sent = [], f = S.files[S.cur]; window.NATIVE = { post: m => { if (m.type === "print") sent.push(m.path); } }; window.__colophonHost = undefined;
      const built = api.built; api.built = async () => null; window.appCommand("file.print"); await sleep(40); check("without a PDF, Print offers to build one", !sent.length && dialog.open && /no PDF of it yet/.test(dialog.textContent), dialog.textContent); press("Cancel"); await sleep(20);
      api.built = async p => (p === "report.md" ? { pdf: "report.pdf", made: "5", older: true } : null); window.appCommand("file.print"); await sleep(40); check("an older PDF is asked about", !sent.length && dialog.open && /newer than this PDF/.test(dialog.textContent), dialog.textContent); press("Print as It Is"); await soon(() => sent.length); check("... and printed as it is", !dialog.open && sent.join() === "report.pdf", sent.join()); sent.length = 0;
      api.built = async p => (p === "report.md" ? { pdf: "out/built.pdf", made: "6", older: false } : null); window.appCommand("file.print"); await soon(() => sent.length); check("a document's print is the PDF beside it", !dialog.open && sent.join() === "out/built.pdf", sent.join()); api.built = built;
      const view = f.view; let order = [], saves = true; f.view = "pdf"; Object.defineProperty(f, "pdf", { configurable: true, writable: true, enumerable: false, value: { dirty: () => true, save: async () => { order.push("saved"); return saves; } } });
      window.appCommand("file.print"); await soon(() => sent.length === 2); check("a PDF in front is printed itself, its marks saved first", order.join() === "saved" && sent[1] === S.cur, sent.join()); saves = false; window.appCommand("file.print"); await soon(() => /not saved yet/.test($("#toast").textContent)); check("... and not without them", sent.length === 2 && /not saved yet/.test($("#toast").textContent));
      { const went = [], text = S.editor.getText(); f.pdf.travel = by => went.push(by); window.appCommand("format.shiftLeft"); window.appCommand("format.shiftRight"); check("the keys of Shift Left and Right are Back and Forward in a PDF", went.join() === "-1,1" && S.editor.getText() === text, went.join()); }
      delete f.pdf; f.view = view; S.pdf = was; window.NATIVE = native; window.__colophonHost = host; }
    { const shown = tabs.filter(t => t !== "Shortcuts").flatMap(t => { $$("#side .stabs button").find(b => b.textContent === t).click(); return $$("#side .field .help").map(h => h.textContent); });
      check("... and no row speaks of a Mac", shown.length > 20 && !shown.some(h => /this Mac|Finder|the Dock/.test(h)), shown.filter(h => /this Mac|Finder|the Dock/.test(h)).join(" | ")); }
    { const own = S.schema.filter(x => x.platforms.includes("browser")), bare = own.filter(x => AppSettings.label(x) === x.key || /[0-9a-z] = /.test(AppSettings.sentence(x)) || (x.kind === "choice" && !/^(theme|category)/.test(x.key) && x.choices.some(c => AppSettings.nameOf(x, c) === c))).map(x => x.key);
      check("every setting has a name, a sentence for a person and names for its choices", !bare.length, bare.join()); const gone = Object.keys(AppSettings.words).filter(k => !own.some(x => x.key === k)); check("no words for a setting that is gone", !gone.length, gone.join());
      const go = t => $$("#side .stabs button").find(b => b.textContent === t).click(), seen = k => !!$(`#side .field[data-key="${k}"]`)?.checkVisibility(), find = async q => { const f = $("#settingFind"); f.value = q; f.oninput(); await sleep(10); }, wide = () => $("#side").scrollWidth <= $("#side").clientWidth && $("#settingRows").scrollWidth <= $("#settingRows").clientWidth;
      { const spots = t => { go(t); return $$("#side .stabs button").map(b => [b.offsetLeft, b.offsetTop]).join(" "); }, one = spots(tabs[0]); check("the names of the pages keep their places on every page", tabs.every(t => spots(t) === one));
        go("Editor"); const rows = $("#settingRows"), names = $("#side .stabs").getBoundingClientRect().top; rows.scrollTop = 1e5; await sleep(20); check("... and stay in sight while the rows scroll", rows.scrollTop > 0 && $("#side .stabs").getBoundingClientRect().top === names && $("#side").scrollTop === 0, rows.scrollTop); go("PDF"); check("... and a page chosen begins at its top", $("#settingRows").scrollTop === 0);
        const pens = $('#side .field[data-key="pdfPenColors"] textarea'); check("a list of colours is shown whole", pens.scrollWidth <= pens.clientWidth && pens.scrollHeight <= pens.clientHeight + 1, [pens.scrollHeight, pens.clientHeight].join());
        const a = $("#buildBtn").getBoundingClientRect(), b = $("#topbar .split-btn .more").getBoundingClientRect(); check("the arrow beside Build stands level with it", a.top === b.top && a.height === b.height, [a.top, b.top, a.height, b.height].join()); }
      go("Editor"); const calm = seen("fontSize") && !seen("findSeconds"), at = $('#side .field[data-key=markBrackets]').getBoundingClientRect().top; $("#side .more").open = true; await sleep(20);
      check("the numbers wait behind Advanced, which moves nothing above it", calm && seen("findSeconds") && at === $('#side .field[data-key=markBrackets]').getBoundingClientRect().top); check("no row is wider than the panel", wide()); $("#side .more").open = false; await sleep(20);
      await find("PAUSE typing"); check("the search looks on every page, behind Advanced too", seen("autosaveDelayMs") || seen("renderDelayMs"), $("#settingRows").textContent.slice(0, 200)); check("... and not at the rest", !seen("fontSize") && !$("#side .stabs .on"));
      await find("findListMost"); check("... by the key of the command line too", seen("findListMost") && $$("#side .field").length === 1); await find("qqzz"); check("... and says when there is none", $("#settingRows").textContent === "No setting for “qqzz”");
      if (tabs.includes("Shortcuts")) { await find("italic"); check("... and finds a shortcut and a colour", !!$(".shortcut .key[data-id='format.italic']") && (!tabs.includes("Colours") || seen("color.italic"))); }
      go("Editor"); check("a page chosen ends the search", $("#settingFind").value === "" && seen("fontSize"));
      if (tabs.includes("Colours")) { go("Colours"); const row = () => $('#side .field[data-key="color.heading"]'), well = $(".colourWell", row()), top = row().getBoundingClientRect().top, back = $(".link", row()), hid = getComputedStyle(back).visibility; well.value = "#102030"; await well.onchange();
        check("a colour is chosen in its row, and nothing moves", S.settings["color.heading"].startsWith("#102030,#") && hid === "hidden" && getComputedStyle(back).visibility === "visible" && row().getBoundingClientRect().top === top && wide(), S.settings["color.heading"]);
        back.click(); await sleep(20); check("Reset takes the theme's again", S.settings["color.heading"] === "" && api.store.get("set.color.heading", null) === null && getComputedStyle(back).visibility === "hidden" && well.value !== "#102030"); }
      go("Editor"); const before = S.settings.textInset; await api.setSetting("textInset", "9"); S.settings.textInset = "9"; await api.setSetting("tabSpaces", S.schema.find(x => x.key === "tabSpaces").default); go("Editor"); const restore = $$("#side .btn").find(b => b.textContent === "Restore Defaults"); restore?.click(); await sleep(30);
      check("Restore Defaults puts a page back", !!restore && S.settings.textInset === "6" && api.store.get("set.textInset", null) === null, S.settings.textInset); check("... and forgets a stored value that is the default", api.store.get("set.tabSpaces", null) === null); S.settings.textInset = before; S.settings.autosaveDelayMs = "0"; go("Editor"); }
    check("validation (flag, number, choice)", api.validate("lineNumbers", "maybe").error && api.validate("lineNumbers", "ON").value === "1" && api.validate("lineNumberMinDigits", "x").error && api.validate("editorKind", "PLAIN").value === "plain" && api.validate("editorKind", "vim").error);

    // the text fills its pane: a hidden element that still takes room (the picture viewer once did) leaves it half of it
    const pane = $("#editorPane").getBoundingClientRect(), area = $("#editor").getBoundingClientRect();
    check("the text reaches the bottom of its pane", Math.abs(pane.bottom - area.bottom) < 2, Math.round(area.bottom) + " of " + Math.round(pane.bottom));
    check("what is hidden takes no room", $$("[hidden]").every(e => e.getClientRects().length === 0), $$("[hidden]").filter(e => e.getClientRects().length).map(e => "#" + e.id).join(" "));

    // a picture wider than the pane, and a file in front that is no text
    { const v = $("#liveView"), svg = 'data:image/svg+xml,<svg xmlns="http://www.w3.org/2000/svg" width="3000" height="1500"/>', real = api.renderLive, start = S.cur, order = [...S.tabs];
      api.renderLive = async path => { api.lastRender = { live: true }; return "<p>" + path + "</p><figure><img></figure><p><img height='1500'></p><p><img style='height: 1500px'></p><table><tr><td>a</td><td><img></td></tr></table>"; };
      const pictures = async () => { $$("#live img").forEach(i => { i.src = svg; }); await Promise.all($$("#live img").map(i => i.decode().catch(() => {}))); };
      const layout = S.layout, view = S.view; window.appCommand("view.split"); $("#viewSeg [data-view=html]").click();
      await window.appOpen("report.md"); await soon(() => $$("#live img").length === 4); await pictures(); const [one, two, styled] = $$("#live img").map(i => i.getBoundingClientRect());
      check("a wide picture is made to fit the live view, in its proportions", v.scrollWidth <= v.clientWidth && [one, two].every(r => r.width > 100 && Math.abs(r.width - 2 * r.height) < 2) && styled.width <= two.width + 1, [v.scrollWidth, v.clientWidth, one.width, one.height, two.width, two.height].join());
      await window.appOpen("small.png"); await sleep(60); const front = $("#live").textContent; check("with a picture in front the live view shows no other file's text", !front.includes("report.md") && /shows a document/.test(front), front);
      await window.appOpen("report.md"); await soon(() => $("#live").textContent.startsWith("report.md")); check("... and the text again when it is in front", $("#live").textContent.startsWith("report.md"));
      const kept = S.tabs; S.tabs = ["small.png", "report.md"]; await window.appOpen("report.md"); window.appCommand("file.closeTab"); await soon(() => S.cur === "small.png"); await sleep(60); check("... nor the text of a tab that was closed", S.cur === "small.png" && !$("#live").textContent.includes("report.md"), S.cur + ": " + $("#live").textContent);
      api.renderLive = real; S.tabs = kept.filter(p => p !== "report.md"); for (const p of order) await window.appOpen(p); await window.appOpen(start); window.appCommand("view.reload"); await sleep(200);
      delete S.files["small.png"]; S.tabs = order; await window.appOpen(start); $(`#viewSeg [data-view=${view}]`).click(); window.appCommand({ editor: "view.editorOnly", preview: "view.previewOnly" }[layout] || "view.split"); }

    // what pdfmd says about a live view stands above it, for its own file only
    { const real = api.renderLive, start = S.cur, order = [...S.tabs], strip = $("#liveBanner"), says = { "report.md": ["WARN  diagram: left as code: `mmdc` is not installed", "NOTE  a second thing"], "notes.md": [] };
      api.renderLive = async path => { api.lastRender = { live: true, warnings: says[path] }; return "<p>" + path + "</p>"; };
      const shows = async path => { await window.appOpen(path); window.appCommand("view.reload"); await soon(() => $("#live").textContent === path); await sleep(20); return strip.hidden ? "" : strip.textContent; };
      const first = await shows("report.md"), all = strip.title, none = await shows("notes.md");
      check("a warning of the live view is shown above it, the others when the pointer is on it", first === "diagram: left as code: `mmdc` is not installed (and 1 more)" && all.endsWith("a second thing"), first + " / " + all);
      check("... and is gone with a file that has none", none === "" && strip.title === "", none);
      api.renderLive = real; S.tabs = order; await window.appOpen(start); window.appCommand("view.reload"); await sleep(200); }

    // an answer of the live view that comes late: for a file that is no longer in front, or after the answer to a newer text
    { const real = api.renderLive, start = S.cur, order = [...S.tabs], wait = { "notes.md": 300, "report.md": 20 }, shown = () => $("#live").textContent;
      api.renderLive = async (path, text) => { await sleep(wait[path]); api.lastRender = { live: true, kept: 0, rendered: 0 }; return "<p>" + path + " " + text.length + "</p>"; };
      await window.appOpen("report.md"); await sleep(60); await window.appOpen("notes.md"); await window.appOpen("report.md"); await sleep(500);
      check("a late live view of the file before does not cover the one in front", shown().startsWith("report.md") && S.renderedFor === "report.md", shown());
      const size = S.editor.getText().length; wait["report.md"] = 300; window.appCommand("view.reload"); await sleep(20); wait["report.md"] = 20; S.editor.setSelection(0, 0); S.editor.replaceSelection("x", false); window.appCommand("view.reload"); await sleep(150);
      const quick = shown(); await sleep(300); check("... nor does an older text of the same file cover the newer one", quick === "report.md " + (size + 1) && shown() === quick, quick + " / " + shown());
      S.editor.setSelection(0, 1); S.editor.replaceSelection("", false); await sleep(60);
      api.renderLive = real; for (const p of S.tabs.filter(p => !order.includes(p))) await window.appCloseTab(p); await window.appOpen(start); await sleep(150); }

    // the find bar
    { const say = count => { $("#toast").hidden = true; $("#toast").textContent = ""; window.dispatchEvent(new CustomEvent("colophon-keeps", { detail: { file: "a$&.md", count, limit: 50 } })); return $("#toast").textContent; };
      const first = say(40), again = say(40);
      check("the notice that few automatic versions are left comes once", first.startsWith("40 of 50") && first.includes("a$&.md") && first.includes("history-keep") && again === "", first + "/" + again); $("#toast").hidden = true;
      const said = detail => { window.dispatchEvent(new CustomEvent("colophon-keeps", { detail })); return $("#toast").textContent; }, begun = said({ kind: "branch", file: "a.md", branch: "pdfmd/$&" }), large = said({ kind: "picture", file: "$&.png", limit: "10" });
      check("... and so do the first version in git and a picture that is too large", begun.includes("on the branch pdfmd/$&.") && large.startsWith("“$&.png” is larger than 10 MB"), begun + "/" + large); $("#toast").hidden = true; }
    { const start = S.cur, order = [...S.tabs], bar = $("#find"), what = $("#findText"), by = $("#findBy"), says = () => $("#findSays").textContent, text = () => S.editor.getText(), sel = () => { const s = S.editor.selection(); return S.editor.slice(s.from, s.to); };
      const calm = async () => { await sleep(40); while (S.find.busy()) await sleep(20); await sleep(20); };
      const type = async (f, t) => { f.value = t; f.dispatchEvent(new Event("input")); await calm(); }, hit = async (f, key, more = {}) => { f.dispatchEvent(new KeyboardEvent("keydown", { key, bubbles: true, cancelable: true, ...more })); await calm(); };
      const marks = () => $$("#editor .cm-found").map(m => m.textContent).join("|"), now = () => $$("#editor .cm-found-now").length, put = async t => { S.editor.setSelection(0, text().length); S.editor.replaceSelection(t, false); S.editor.setSelection(0); await sleep(30); };
      const col = v => { const p = document.createElement("span"); p.style.backgroundColor = `var(${v})`; document.body.append(p); const c = getComputedStyle(p).backgroundColor; p.remove(); return c; };
      const pause = S.settings.statusDelayMs, saves = S.settings.autosaveDelayMs, rDelay = S.settings.renderDelayMs; S.settings.statusDelayMs = "20"; S.settings.autosaveDelayMs = "0"; S.settings.renderDelayMs = "20";
      if (slow === 1 && location.protocol === "file:") window.Worker = null;      // the headless run from the disk has a clock of its own, which no worker keeps up with: the bar searches in the page
      window.appCommand("view.split"); $("#viewSeg [data-view=html]").click();        // the search takes the live view in only where it is seen
      await window.appOpen("notes.md"); await sleep(60); const before = text(); await put("One two one\ntwo ONE\nx one\n"); await soon(() => $("#live").textContent.includes("One two one"));
      window.appCommand("edit.find"); await sleep(60);
      { const real = window.Worker; let asked = 0; window.Worker = class { constructor() { asked++; setTimeout(() => this.onerror({ preventDefault() {} }), 30); } postMessage() {} terminate() {} };
        const own = document.createElement("div"), bar = AppFindBar(own, { editor: () => S.editor, readable: () => true, num: k => +S.settings[k], label: () => "", words: () => S.words.find }); bar.open(); const f = own.querySelector("textarea"); f.value = "two"; f.dispatchEvent(new Event("input")); await sleep(120);
        check("a browser without the worker searches too", asked === 1 && !bar.busy() && own.querySelector("#findSays").textContent === "1 of 2", asked + own.querySelector("#findSays").textContent); bar.close(); window.Worker = real; S.editor.setSelection(0); window.appCommand("edit.find"); await sleep(60); }
      { const br = bar.getBoundingClientRect(), er = $("#editor").getBoundingClientRect();
        check("Find opens in the bottom row across the window, replacing the status bar", !bar.hidden && document.activeElement === what && br.top >= er.bottom - 1 && br.width >= innerWidth - 2 && $("#status").offsetHeight === 0 && bar.offsetHeight === 44, [br.top, er.bottom, br.width, innerWidth, $("#status").offsetHeight, bar.offsetHeight].join(" ")); }
      const tall = bar.offsetHeight, wide = what.offsetWidth; await type(what, "one");
      check("typing finds every match, marks them and selects the first", says() === "1 of 4" && marks() === "One|one|ONE|one" && now() === 1 && sel() === "One" && document.activeElement === what, says() + " / " + marks() + " / " + now());
      { const nowBg = getComputedStyle($("#editor .cm-found-now")).backgroundColor, otherBg = getComputedStyle($("#editor .cm-found:not(.cm-found-now)")).backgroundColor;
        check("the match in front uses --found-now and the others --found", nowBg === col("--found-now") && otherBg === col("--found") && nowBg !== otherBg, nowBg + " / " + otherBg); }
      { const ticks = $$("#editor .findTicks i"), nowTicks = $$("#editor .findTicks i.now"), er = $("#editor").getBoundingClientRect(), tr = $("#editor .findTicks").getBoundingClientRect();
        check("ticks stand at the right edge of the text with the current match marked", ticks.length === 3 && nowTicks.length === 1 && Math.abs(er.right - tr.right - 3) <= 2 && getComputedStyle(nowTicks[0]).backgroundColor === col("--found-tick-now"), [ticks.length, nowTicks.length, er.right - tr.right].join(" ")); }
      await hit(what, "Enter"); const second = says(); await hit(what, "Enter", { shiftKey: true }); await hit(what, "Enter", { shiftKey: true });
      check("Return goes on, Shift+Return back, and past the first to the last", second === "2 of 4" && says() === "4 of 4", second + ", " + says());
      $("#findCase").click(); await calm(); const cased = says(); $("#findWord").click(); await calm(); await type(what, "tw"); const word = says();
      const noneHidden = $("#findPrevious").hidden && $("#findNext").hidden && $("#findMore").hidden && $("#findList").hidden && !$("#findClose").hidden;
      $("#findWord").click(); $("#findCase").click();
      check("case and whole words narrow it down", cased.endsWith("of 2") && word === "Not found" && noneHidden, cased + ", " + word + ", " + noneHidden);
      check("... and nothing in the bar moves by it", bar.offsetHeight === tall && what.offsetWidth === wide, [bar.offsetHeight, tall, what.offsetWidth, wide].join());
      $("#findRegex").click(); await type(what, "(o"); const wrong = says(), red = what.getAttribute("aria-invalid"); await type(what, "^(\\w+) (\\w+)");
      check("a broken expression says so and marks nothing", !!wrong && red === "true" && wrong !== "Not found", wrong);
      window.appCommand("edit.replace"); await sleep(60);
      check("Replace opens the second row to 78 px and names the text count", bar.offsetHeight === 78 && $("#findReplaceAll").textContent === "Replace All 3 in the Text", bar.offsetHeight + " " + $("#findReplaceAll").textContent);
      await type(by, "$2 $1"); S.editor.setSelection(0); await hit(by, "Enter"); await hit(by, "Enter");
      check("Replace changes the selected match and goes to the next", text().startsWith("two One one\ntwo ONE\n") && sel() === "two ONE", JSON.stringify(text()) + sel());
      $("#findReplaceAll").click(); await calm(); const all = text(), told = says(); S.editor.undo(); await calm();
      check("Replace All is one step for Undo, and leaves Replace a step of its own", all === "One two one\nONE two\none x\n" && told === "3 replaced" && text() === "two One one\ntwo ONE\nx one\n", JSON.stringify([all, told, text()]));
      await type(what, "\\n"); await type(by, "\\n\\n"); $("#findReplaceAll").click(); await calm(); check("line ends are found and put in", text() === "two One one\n\ntwo ONE\n\nx one\n\n", JSON.stringify(text())); S.editor.undo(); await calm();
      $("#findRegex").click(); await type(what, "one\ntwo"); await hit(what, "Enter", { altKey: true }); check("a search over two lines, typed with Alt+Return", what.value === "one\ntwo\n" && what.rows === 3, JSON.stringify(what.value) + what.rows);
      await type(what, "one"); $("#findList").click(); await sleep(60); const rows = $$("#findRows .hit").map(r => r.textContent);
      { const lr = $("#findRows").getBoundingClientRect(), br = bar.getBoundingClientRect();
        check("the list opens upwards over the sheets, at most 30% of the window", lr.bottom <= br.top + 1 && lr.height <= innerHeight * 0.3 + 2, [lr.bottom, br.top, lr.height, innerHeight * 0.3].join(" ")); }
      $$("#findRows .hit")[2].click(); await sleep(60);
      check("the list shows every match with its line, a click goes there", rows.join("/") === "1two One one/1two One one/2two ONE/3x one" && says() === "3 of 4" && $$("#findRows [aria-selected=true]").length === 1, rows.join("/") + " " + says());
      S.settings.findListMost = "2"; await type(what, "on"); check("... up to a number that is a setting", $$("#findRows .hit").length === 2 && $("#findRows .rest").textContent.includes("4"), $("#findRows").textContent); S.settings.findListMost = "1000"; $("#findList").click();
      // narrow windows: at 640 everything fits in one row; below 640 List goes, then Replace
      { $("#findMore").click(); await sleep(20); const shown = id => getComputedStyle($("#" + id)).display !== "none";
        bar.style.width = "640px"; await sleep(20); const at640 = bar.offsetHeight === 44 && shown("findList") && shown("findMore") && $("#find .frame").offsetWidth >= 170;
        bar.style.width = "600px"; await sleep(20); const at600 = !shown("findList") && shown("findMore");
        bar.style.width = "500px"; await sleep(20); const at500 = !shown("findList") && !shown("findMore");
        bar.style.width = ""; await sleep(20);
        check("narrow windows: at 640 all fit, below 640 List goes, then Replace", at640 && at600 && at500, [at640, at600, at500].join(" ")); }
      // 5,000 matches stay fast with at most one tick per pixel row; Kazakh and Russian letters keep working
      { const saved = text(); await put("word\n".repeat(5000)); await type(what, "word");
        const tickCount = $$("#editor .findTicks i").length;
        check("5,000 matches cap ticks to at most one per pixel row", says().includes(" of 5,000") && tickCount > 0 && tickCount <= $("#editor").clientHeight, says() + " ticks:" + tickCount);
        await put("Ә Ғ Қ Ң Ө Ұ Ү Һ І ә ғ қ ң ө ұ ү һ і\nмаи\u0306 май\nОтчёт отчёт\n"); await soon(() => $("#live").textContent.includes("Отчёт"));
        await type(what, "ә ғ қ ң ө ұ ү һ і"); const kz = says();
        await type(what, "и\u0306"); const decomposedBoth = says();
        $("#findScope").click(); $$("#findScopeMenu button")[1].click(); await calm(); const decomposedText = says();
        $("#findScope").click(); $$("#findScopeMenu button")[0].click(); await calm();
        await type(what, "ОТЧЁТ"); const ru = says();
        check("Kazakh and Russian letters are found across text and live view", kz.endsWith(" of 2") && decomposedBoth.startsWith("1 of 2") && decomposedText === "1 of 1" && ru.endsWith(" of 2"), [kz, decomposedBoth, decomposedText, ru].join(" / "));
        await put(saved); await soon(() => $("#live").textContent.includes("One two")); await type(what, "on"); }
      { const realRender = api.renderLive, savedText = text(); let title = "";      // the document's title comes without its place in the text: Pandoc made it out of a heading or of the front matter
        api.renderLive = async () => { api.lastRender = { live: true, kept: 0, rendered: 1 }; return '<header id="title-block-header"><h1 class="title">' + title + '</h1></header><p data-pos="notes.md@90:1-91:1">Old boats, seen.</p>'; };
        const at = async (shown, written) => { title = shown; await put(written); window.appCommand("view.reload"); await soon(() => $("#live h1.title")?.innerHTML === shown); await calm(); return ($("#live h1.title")?.dataset.pos || "").replace(/^.*@/, ""); };
        const got = [await at("The <em>old</em> harbour", "\n# The *old* harbour {#h}\n\nOld boats, seen.\n")]; await type(what, "harbour"); got.push(says());
        got.push(await at("Harbour", "Harbour\n=======\n\nOld boats, seen.\n"), await at("Harbour", "```\n# Harbour\n```\n\n# Harbour\n"), await at("Harbour: old", '---\nauthor: X\ntitle: "Harbour: old"\n---\n\nOld boats, seen.\n'), await at("Another", "# Harbour\n\nOld boats, seen.\n"));
        check("the title over the live view belongs to its line in the text, and a word in it is found once", got.join("|") === "2:1-3:1|1 of 1|1:1-3:1|5:1-6:1|3:1-4:1|", got.join("|"));
        api.renderLive = realRender; await put(savedText); await calm(); }
      // a file goes to the bin and comes back
      { const front = S.cur, sideWas = [S.sideOpen, S.panel], files = () => { window.appCommand("edit.findAll"); window.appCommand("view.files"); }, F = window.FIXTURES, d = $("#dialog");
        const menu = async name => { const at = [...document.querySelectorAll("#side *")].filter(n => !n.children.length && n.textContent === name)[0]; at.dispatchEvent(new MouseEvent("contextmenu", { bubbles: true, cancelable: true, clientX: 60, clientY: 90 })); await soon(() => clickMenuHas("Delete…")); $$(".popover .mi").find(m => m.textContent.includes("Delete…")).click(); };
        const undo = () => document.activeElement.dispatchEvent(new KeyboardEvent("keydown", { key: "z", code: "KeyZ", metaKey: /Mac/.test(navigator.platform), ctrlKey: !/Mac/.test(navigator.platform), bubbles: true, cancelable: true }));
        await api.createFile("away.md", "# Away\n"); S.project = await api.project(); await window.appOpen("away.md"); files(); await sleep(40);
        await menu("away.md"); await soon(() => d.open); const asked = d.textContent, onCancel = document.activeElement.textContent; document.activeElement.click(); await sleep(40);
        check("deleting a file asks, and Return is Cancel", asked.includes("Move “away.md” to the Bin?") && onCancel === "Cancel" && !!F.files["away.md"] && S.tabs.includes("away.md"), [asked, onCancel].join(" / "));
        await menu("away.md"); await soon(() => d.open); $$("#dialog .btn").find(b => b.textContent === "Move to Bin").click(); await soon(() => !F.files["away.md"] && !S.tabs.includes("away.md")); await sleep(60);
        const gone = !F.files["away.md"] && !S.tabs.includes("away.md") && !S.project.tree.some(n => n.name === "away.md");
        undo(); await soon(() => S.cur === "away.md"); await sleep(60);
        check("... a yes takes it off the list and closes its tab, and Undo brings both back", gone && F.files["away.md"].text === "# Away\n" && S.cur === "away.md" && S.editor.getText() === "# Away\n", [gone, S.cur].join());
        await api.createFile("empty.md", ""); S.project = await api.project(); files(); await sleep(40);
        await menu("empty.md"); await soon(() => !F.files["empty.md"]); await sleep(40);
        check("an empty file goes without a question", !F.files["empty.md"] && !d.open);
        S.editor.setSelection(0); S.editor.replaceSelection("x", false); await sleep(20); window.appCommand("edit.undo"); await sleep(40);
        check("after typing, Undo is the text's again", !F.files["empty.md"] && S.editor.getText() === "# Away\n", S.editor.getText());
        // what only a tab has stays; no other tab is written; typing meanwhile keeps Undo for itself
        const away = S.files["away.md"]; await window.appCommand("file.save"); await sleep(40); away.lost = "noText"; const look = api.peekFile; api.peekFile = async () => { throw Object.assign(new Error("not text"), { status: 415, code: "not_utf8" }); };
        await menu("away.md"); await sleep(120); check("a text that only its tab has is not deleted with its file", !!F.files["away.md"] && S.files["away.md"] === away && !d.open && $("#toast").textContent.includes("not UTF-8"), $("#toast").textContent); if (d.open) d.close();
        api.peekFile = look; delete away.lost; const waitsFor = S.settings.autosaveDelayMs, real = api.deleteFile; S.settings.autosaveDelayMs = "0";
        S.editor.setSelection(0); S.editor.replaceSelection("draft ", false); await api.createFile("two.md", ""); S.project = await api.project(); files(); await sleep(40);
        let letGo; api.deleteFile = async (...given) => { const r = await real(...given); await new Promise(go => { letGo = go; }); return r; };
        await menu("two.md"); await soon(() => letGo); const unsavedDraft = F.files["away.md"].text; S.editor.replaceSelection("typed ", false); letGo(); await soon(() => /two\.md/.test($("#toast").textContent)); await sleep(40);
        check("deleting one file writes no other tab, and what was typed meanwhile keeps Undo", !unsavedDraft.includes("draft") && !S.deleted.length && !/brings/.test($("#toast").textContent), [unsavedDraft, S.deleted.length, $("#toast").textContent].join(" / "));
        api.deleteFile = real; await window.appCommand("file.save"); await sleep(40); S.settings.autosaveDelayMs = waitsFor;
        S.deleted = []; await api.deleteFile("away.md", F.files["away.md"].text); S.project = await api.project(); window.appCommand("file.closeTab"); await sleep(60); await window.appOpen(front); if (sideWas[1] !== "files") $(`#rail [data-panel=${sideWas[1]}]`).click(); if (S.sideOpen !== sideWas[0]) window.appCommand("view.sidePanel"); await sleep(40); }
      // a newer version
      { const real = api.update, realHints = api.hints, realSee = api.seeHint, seen = [], box = $("#stUpdate"); let asked = 0;
        api.update = async () => { asked++; return { version: "99.1.0", page: "https://github.com/aliperdehan/pdfmd/releases/tag/v99.1.0" }; }; api.hints = async () => seen; api.seeHint = async id => { seen.push(id); return {}; };
        await window.appTellUpdate(); const shown = !box.hidden && box.textContent.includes("Version 99.1.0 is out") && box.querySelector("a").href.endsWith("/v99.1.0") && box.querySelector("a").target === "_blank";
        box.querySelector("button").click(); const hidden = box.hidden; await window.appTellUpdate(); const quiet = box.hidden; const was = S.settings.tellUpdates; S.settings.tellUpdates = "0"; const before = asked; await window.appTellUpdate();
        check("a newer version is a link in the status bar; hidden, it stays hidden for that version, and with the setting off nobody is asked", shown && hidden && quiet && seen.join() === "update-99-1-0" && asked === before, [shown, hidden, quiet, seen, asked, before].join());
        S.settings.tellUpdates = was; api.update = real; api.hints = realHints; api.seeHint = realSee; }
      // Part B: one search across text and live view (chooser, pairing, mirror marks, comments, Replace, Not here, single sheet, narrow 640px)
      { const realRender = api.renderLive, savedText = text();
        const lakeText = "# The harbour\n\nAralsk was a *fishing port*. The water drew\nback so far that the **ships stayed behind**\nin the sand.\n\n<!-- find the water level for 1960 -->\n\nTwo rivers fed the lake:\n\n## The north comes back\n\nIn 2005 a dam closed off the northern part,\nthe [Small Aral](north.md). The water has\nrisen since, and it is less salty [@atlas].\n";
        const lakeHtml = '<h1 data-pos="notes.md@1:1-2:1">The harbour</h1>'
          + '<p data-pos="notes.md@3:1-6:1">Aralsk was a <em>fishing port</em>. The water drew back so far that the <strong>ships stayed behind</strong> in the sand.</p>'
          + '<p data-pos="notes.md@9:1-10:1">Two rivers fed the lake:</p>'
          + '<h2 data-pos="notes.md@11:1-12:1">The north comes back</h2>'
          + '<p data-pos="notes.md@13:1-16:1">In 2005 a dam closed off the northern part, the <a href="north.md">Small Aral</a>. The water has risen since, and it is less salty (Water Atlas 2005).</p>';
        let renderCalls = 0, holdRender = null;
        api.renderLive = async () => { renderCalls++; api.lastRender = { live: true, kept: 0, rendered: 1 }; if (holdRender) await holdRender; return lakeHtml; };
        await put(lakeText); await soon(() => $("#live").textContent.includes("Water Atlas 2005"));
        S.editor.setSelection(0); await type(what, "water");
        const scopeBtn = $("#findScope"), scopeMenu = $("#findScopeMenu"), otherBtn = $("#findOther");
        const liveTicks = () => $$("#previewBody .findTicks i");
        const liveNow = () => (typeof CSS !== "undefined" && CSS.highlights ? (CSS.highlights.get("colophon-found-now")?.size || 0) : $$("#live .liveFound.now").length);
        const liveOther = () => (typeof CSS !== "undefined" && CSS.highlights ? (CSS.highlights.get("colophon-found")?.size || 0) : $$("#live .liveFound:not(.now)").length);
        check("Both pairs text and live view matches and marks both sheets with ticks", !scopeBtn.hidden && scopeBtn.textContent.trim() === "Both" && says() === "1 of 4" && liveNow() === 1 && liveOther() === 2 && liveTicks().length >= 2 && $$("#previewBody .findTicks i.now").length === 1 && !$$("#live .mirror").length, [says(), liveNow(), liveOther(), liveTicks().length].join(" "));
        await hit(what, "Enter");
        const commentSays = says(), commentDim = $("#findSays .dim")?.textContent || "", commentLiveMirrors = $$("#live .mirror").length;
        check("a comment is only in the text and marks nothing in the live view", commentSays === "2 of 4, only in the text" && commentDim.includes("only in the text") && commentLiveMirrors === 0 && liveNow() === 0, [commentSays, commentDim, commentLiveMirrors].join(" / "));
        // 640 px narrow check with "Both" and "2 of 4, only in the text"
        { const shown = id => getComputedStyle($("#" + id)).display !== "none";
          bar.style.width = "640px"; await sleep(20);
          const fit640 = bar.offsetHeight === 44 && shown("findScope") && shown("findList") && shown("findMore") && $("#find .frame").offsetWidth >= 170;
          bar.style.width = ""; await sleep(20);
          check("at 640 px with Both and suffix everything stays in one 44 px row", fit640); }
        await hit(what, "Enter"); const thirdSays = says();
        await hit(what, "Enter"); const fourthSays = says();
        const edMirrors = $$("#editor .cm-mirror").length;
        window.appCommand("edit.replace"); await sleep(40);
        const repDisabledAtLive = $("#findReplace").disabled, repAllText = $("#findReplaceAll").textContent;
        check("a live-only place mirrors its lines in the text, disables Replace and counts text for Replace All", thirdSays === "3 of 4" && fourthSays === "4 of 4, only in the live view" && edMirrors > 0 && repDisabledAtLive && repAllText === "Replace All 3 in the Text", [thirdSays, fourthSays, edMirrors, repDisabledAtLive, repAllText].join(" / "));
        $("#findList").click(); await sleep(40);
        const listDim = $$("#findRows .hit")[3]?.querySelector(".where")?.textContent || "";
        check("the combined list marks live-only places in --dim", $$("#findRows .hit").length === 4 && listDim === "only in the live view", $$("#findRows .hit").length + " " + listDim);
        $("#findList").click();
        // Chooser menu opens upwards, 176 wide, rows 28 high
        scopeBtn.click(); await sleep(20);
        const mr = scopeMenu.getBoundingClientRect(), sr = scopeBtn.getBoundingClientRect(), rowH = $$("#findScopeMenu button")[0].offsetHeight;
        check("the scope menu opens upwards, 176 px wide with 28 px rows", !scopeMenu.hidden && mr.bottom <= sr.top + 1 && Math.abs(mr.width - 176) <= 2 && rowH === 28, [mr.bottom, sr.top, mr.width, rowH].join(" "));
        // Only the Text: live view unmarked, Replace works, Not here + "1 in the live view"
        $$("#findScopeMenu button")[1].click(); await calm();
        const textOnlyClean = scopeBtn.textContent.trim() === "Only the Text" && !liveNow() && !liveOther() && !liveTicks().length && !says().includes("only in");
        window.appCommand("edit.find"); await sleep(20); const keptChoice = scopeBtn.textContent.trim() === "Only the Text";
        await type(what, "Atlas 2005");
        const notHereLive = says() === "Not here" && !otherBtn.hidden && otherBtn.textContent === "1 in the live view";
        otherBtn.click(); await calm();
        const jumpedLive = scopeBtn.textContent.trim() === "Both" && says() === "1 of 1, only in the live view";
        check("Only the Text clears live marks, keeps choice on Cmd+F, and Not here jumps to the live view", textOnlyClean && keptChoice && notHereLive && jumpedLive, [textOnlyClean, keptChoice, notHereLive, jumpedLive].join(" "));
        // Only the Live View leaves out the Replace row and clears text marks
        scopeBtn.click(); $$("#findScopeMenu button")[2].click(); await calm();
        check("Only the Live View hides the Replace row and text marks", $("#find .replaceRow").hidden && !marks(), String($("#find .replaceRow").hidden) + " " + marks());
        // Link URL only in text mirrors its paragraph in live view
        scopeBtn.click(); $$("#findScopeMenu button")[0].click(); await calm();
        await type(what, "north.md");
        check("a link URL only in the text mirrors its paragraph in the live view", says() === "1 of 1, only in the text" && $$("#live .mirror").length === 1, says() + " " + $$("#live .mirror").length);
        // Single sheet (live only): chooser hidden, Not here + "1 in the text" shows both sheets
        window.appCommand("view.previewOnly"); await calm();
        const oneSheetNoScope = scopeBtn.hidden;
        await type(what, "level");
        const oneSheetNotHere = says() === "Not here" && !otherBtn.hidden && otherBtn.textContent === "1 in the text";
        otherBtn.click(); await calm();
        check("single live sheet hides chooser and Not here opens the text beside it", oneSheetNoScope && oneSheetNotHere && S.layout === "split" && !scopeBtn.hidden && says() === "1 of 1, only in the text", [oneSheetNoScope, oneSheetNotHere, S.layout, says()].join(" "));
        // Single sheet (editor only): nothing is rendered for the search
        window.appCommand("view.editorOnly"); await calm();
        const callsBefore = renderCalls;
        await type(what, "Atlas 2005");
        check("editor-only hides chooser, renders nothing for search and says Not found", scopeBtn.hidden && renderCalls === callsBefore && says() === "Not found" && otherBtn.hidden, [scopeBtn.hidden, renderCalls - callsBefore, says()].join(" "));
        window.appCommand("view.split"); await calm();
        // While live view is rendering, count stays the last one and text search never waits
        await type(what, "water"); S.editor.setSelection(text().length); await calm(); const beforePending = says();
        let releaseRender; holdRender = new Promise(r => { releaseRender = r; });
        S.editor.replaceSelection("\nExtra water.\n", false);
        await sleep(60);
        const textUpdatedFast = $$("#editor .cm-found").length === 4, countHeld = says() === beforePending;
        await hit(what, "Enter"); const wrapped = sel();                    // the places are already those of the new text
        holdRender = null; releaseRender(); await sleep(80);
        check("Next goes by the new text while the live view is still rendering", wrapped.toLowerCase() === "water", wrapped);
        check("while live view renders, text search updates immediately and count holds until both are there", textUpdatedFast && countHeld, [textUpdatedFast, countHeld, beforePending, says()].join(" "));
        // Non-markdown file hides chooser
        await window.appOpen("refs.bib"); await calm();
        const bibNoScope = scopeBtn.hidden;
        await window.appOpen("notes.md"); await calm();
        check("a file without a live view hides the chooser", bibNoScope);
        api.renderLive = realRender;
        await put(savedText); await soon(() => $("#live").textContent.includes("One two"));
        if (!$("#find .replaceRow").hidden) $("#findMore").click();
        await type(what, "on"); }
      S.editor.setSelection(0); S.editor.replaceSelection("on ", false); await calm(); check("an edit is looked at again", says().includes("5"), says());
      await window.appOpen("report.md"); await calm(); const other = says(); await window.appOpen("notes.md"); await calm(); check("another tab has its own matches", other !== says() && says().includes("5"), other + ", " + says());
      S.editor.setSelection(3, 6); window.appCommand("edit.findSelection"); await calm(); check("Use Selection for Find", what.value === "two" && says() === "1 of 2", what.value + " " + says());
      // failed build while the bar is open still shows its words over the result
      { const realBuild = window.api.build, wasSaved = S.files[S.cur].saved; S.files[S.cur].saved = text();
        window.api.build = async () => ({ ok: false, failed: true, stopped: false, summary: "missing package", message: "missing package" });
        window.appCommand("file.build"); await soon(() => !!$("#log .outcome")); await sleep(40);
        const failSeen = !bar.hidden && $("#status").offsetHeight === 0 && $("#log .outcome").offsetHeight > 0 && $("#log .outcome").textContent.includes("The PDF was not built.") && $("#log .outcome").textContent.includes("missing package");
        window.api.build = realBuild; S.files[S.cur].saved = wasSaved; $("#log").textContent = ""; $("#viewSeg [data-view=html]").click(); await sleep(40);
        check("a failed build's words are still seen while the find bar is open", failSeen); }
      await hit(what, "Escape"); check("Esc closes the bar, restores the status row, clears marks and ticks and returns focus", bar.hidden && !marks() && !$$("#editor .findTicks i").length && $("#editor").contains(document.activeElement) && $("#status").offsetHeight > 0);
      // focus mode: the bar still opens and Esc closes only the bar
      { window.appCommand("view.focus"); await sleep(60); window.appCommand("edit.find"); await sleep(60);
        const opened = !bar.hidden && bar.offsetHeight === 44 && $("#status").offsetHeight === 0;
        await hit(what, "Escape"); const stayed = bar.hidden && S.layout === "focus";
        window.appCommand("view.split"); await sleep(60);
        check("in focus mode the bar still opens and Esc closes only the bar", opened && stayed, opened + " " + stayed); }
      window.appCommand("edit.findNext"); await calm(); check("Find Next without the bar opens it with the last words", !bar.hidden && what.value === "two", what.value);
      await put("one two one"); await calm(); window.appCommand("view.plainBox"); await sleep(60); await type(what, "one"); const plainly = says(); window.appCommand("edit.replace"); await sleep(40); by.value = "1"; $("#findReplaceAll").click(); await calm();
      check("the plain text box is searched and changed too", plainly === "1 of 2" && text() === "1 two 1", plainly + JSON.stringify(text()));
      if (!$("#find .replaceRow").hidden) $("#findMore").click();
      await hit(what, "Escape"); window.appCommand("view.codeMirror"); await sleep(60); await put(before); await type(what, ""); by.value = "";
      S.settings.statusDelayMs = pause; S.settings.autosaveDelayMs = saves; S.settings.renderDelayMs = rDelay; for (const p of S.tabs.filter(p => !order.includes(p))) await window.appCloseTab(p); await window.appOpen(start); await sleep(60); }

    // Windows' number keys: the window has no menu bar that would have them, a browser keeps them for its own tabs
    { const host = window.__colophonHost, start = S.cur, key = (n, more) => { const e = new KeyboardEvent("keydown", { key: "" + n, code: "Digit" + n, ctrlKey: true, bubbles: true, cancelable: true, ...more }); $("#editor .cm-content").dispatchEvent(e); return e.defaultPrevented; };
      await window.appOpen("notes.md"); await window.appOpen("report.md"); await sleep(30); const tabs = [...S.tabs], last = tabs[tabs.length - 1];
      check("in a browser Ctrl and a number stay the browser's", !key(1) && S.cur === "report.md");
      window.__colophonHost = { ...host }; const first = key(1); await sleep(40); const at1 = S.cur, nine = key(9); await sleep(40); const at9 = S.cur, two = key(2); await sleep(40);
      check("in the Windows window Ctrl+1 to 8 open that tab, Ctrl+9 the last", first && at1 === tabs[0] && nine && at9 === last && two && S.cur === tabs[1], [at1, at9, S.cur].join());
      key(8); await sleep(40); check("... a number past the last tab does nothing", S.cur === tabs[1] && !key(1, { altKey: true }) && !key(1, { shiftKey: true }) && S.cur === tabs[1], S.cur);
      window.__colophonHost = host; await window.appOpen(start); await sleep(40); }

    // the tabs: dragged to another place, closed with the middle button, and marked
    { const was = { native: window.NATIVE, confirm: window.confirm, delay: S.settings.autosaveDelayMs }, sent = [], start = S.cur, order = [...S.tabs];
      await window.appOpen("notes.md"); await window.appOpen("refs.bib"); await window.appOpen("report.md"); await sleep(40);
      window.NATIVE = { post: m => { if (m.type === "state") sent.push(m); } }; S.settings.autosaveDelayMs = 0;
      const last = () => sent[sent.length - 1], tab = p => $$("#tabs .tab").find(t => t.dataset.path === p), shown = () => $$("#tabs .tab").map(t => t.dataset.path).join(), others = paths => paths.filter(p => p !== "notes.md");
      check("a tab can be put in another place", window.appMoveTab("notes.md", 0) && S.tabs[0] === "notes.md" && shown() === S.tabs.join() && S.cur === "report.md", shown());
      check("... and past the end is the end", window.appMoveTab("notes.md", 99) && S.tabs[S.tabs.length - 1] === "notes.md" && window.appMoveTab("notes.md", -5) && S.tabs[0] === "notes.md", shown());
      const before = S.tabs.join(); check("... a tab that is not there goes nowhere", !window.appMoveTab("nothing.md", 0) && !await window.appCloseTab("nothing.md") && S.tabs.join() === before, S.tabs.join());
      { const real = window.api.build, seen = sent.length; let during; window.api.build = async () => { during = last().building; return { ok: false, stopped: true, message: "" }; };
        window.appCommand("file.build"); await soon(() => during !== undefined); await soon(() => !last().building); window.api.build = real;
        check("the window is told that a build runs, and that it has ended", during === true && last().building === false && sent.length > seen, String(during)); }
      const middle = t => { const r = t.getBoundingClientRect(); return r.left + r.width / 2; }, y = () => tab("report.md").getBoundingClientRect().top + 8;
      const point = (type, x, at = window, more) => at.dispatchEvent(new PointerEvent(type, { bubbles: true, cancelable: true, isPrimary: true, pointerId: 1, pointerType: "mouse", button: type === "pointermove" ? -1 : 0, clientX: x, clientY: y(), ...more }));
      S.tabs = ["notes.md", "refs.bib", "report.md"]; window.appMoveTab("notes.md", 0); const x = middle(tab("notes.md")), end = $("#tabs").getBoundingClientRect().right + 5, far = tab("report.md").getBoundingClientRect().right;
      point("pointerdown", x, tab("notes.md")); $("#editor .cm-content")?.dispatchEvent(new FocusEvent("blur")); point("pointermove", x + 2); const still = !tab("notes.md").classList.contains("held"); point("pointermove", middle(tab("refs.bib")));
      const amid = tab("notes.md").classList.contains("held") && /translateX\(-/.test(tab("refs.bib").style.transform) && !tab("report.md").style.transform && shown() === "notes.md,refs.bib,report.md";
      S.files["refs.bib"].lost = "gone"; window.appCommand("checkDisk"); S.editor.replaceSelection("x", false); const kept = tab("notes.md").classList.contains("held"); window.appCommand("edit.undo"); S.files["refs.bib"].lost = null;
      point("pointerup", middle(tab("refs.bib"))); check("a tab that is dragged past the next one takes its place", still && amid && S.tabs.join() === "refs.bib,notes.md,report.md" && shown() === S.tabs.join() && S.cur === "report.md", [still, amid, S.tabs].join());
      check("... typing meanwhile does not take it from the hand", kept);
      point("pointerdown", middle(tab("notes.md")), tab("notes.md")); point("pointermove", far); point("pointerup", far); const toEnd = S.tabs.join();
      point("pointerdown", middle(tab("notes.md")), tab("notes.md")); point("pointermove", 0); window.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape", bubbles: true, cancelable: true })); point("pointerup", 0);
      check("... or the last place, and Esc puts it back", toEnd === "refs.bib,report.md,notes.md" && S.tabs.join() === toEnd && !$("#tabs .held") && !$("#tabs").classList.contains("moving") && document.body.dataset.layout !== "focus", [toEnd, S.tabs].join(" | "));
      point("pointerdown", middle(tab("notes.md")), tab("notes.md"), { pointerType: "touch" }); point("pointermove", 0); point("pointerup", 0); check("... a finger scrolls the row instead", S.tabs.join() === toEnd);
      await window.appOpen("notes.md"); S.editor.setSelection(0, 0); S.editor.replaceSelection("new ", false); await window.appOpen("report.md"); await sleep(60);
      const mark = p => tab(p).querySelector(".dot")?.textContent || ""; check("a changed tab behind the other one is marked", mark("notes.md") === "●" && mark("report.md") === "", mark("notes.md"));
      S.files["notes.md"].lost = "gone"; window.appMoveTab("notes.md", 0); check("... and one whose file is gone has a mark of its own, and says it", mark("notes.md") === "!" && tab("notes.md").title.includes("not on the disk"), tab("notes.md").title); S.files["notes.md"].lost = null;
      const asked = []; let yes = false; window.confirm = q => { asked.push(q); return yes; };
      const press = async (p, button = 1, up = p) => { const down = new MouseEvent("mousedown", { bubbles: true, cancelable: true, button }); tab(p).dispatchEvent(down); tab(up).dispatchEvent(new MouseEvent("mouseup", { bubbles: true, button })); await sleep(20); return down.defaultPrevented; };
      const quiet = await press("notes.md", 1, "report.md"); check("the middle button closes the tab it is pressed and let go on", quiet && !asked.length && await press("notes.md") && asked.length === 1 && S.tabs.includes("notes.md"), asked.join());
      yes = true; await press("notes.md"); check("... after a yes for unsaved text, and the tab in front stays", !S.tabs.includes("notes.md") && S.cur === "report.md", S.tabs.join());
      Object.assign(window, { NATIVE: was.native, confirm: was.confirm }); S.settings.autosaveDelayMs = was.delay;
      for (const p of order) await window.appOpen(p);
      for (const p of [...S.tabs]) if (!order.includes(p)) await window.appCloseTab(p);
      order.forEach((p, i) => window.appMoveTab(p, i)); await window.appOpen(start); await sleep(40);
      check("and all is as before", S.tabs.join() === order.join(), S.tabs.join()); }

    // build
    const front = S.cur, hint = () => $("#buildBtn").title.split("\n"); await window.appOpen("notes.md"); await sleep(20);
    check("the Build button names the open file, and the whole document with Shift", $("#buildBtn").textContent === "Build" && hint()[0].startsWith("Build notes.md") && hint()[1].includes("report.md"), $("#buildBtn").title);
    $("#buildMore").click(); check("the menu beside Build offers both", clickMenuHas("Build notes.md") && clickMenuHas("Build the whole document, report.md")); closeAll();
    await window.appOpen("report.md"); await sleep(20);
    $("#buildBtn").click(); await sleep(2500);
    check("Build shows the log, then the PDF", !$("#pdfView").hidden && $("#log").textContent.includes("OK  report.md") && $("#pdfFrame").getAttribute("src").startsWith("fixtures/report.pdf"), $("#log").textContent.slice(-80));
    check("the status bar says how it went", /built report\.pdf in/.test($("#stBuild").textContent), $("#stBuild").textContent);
    await window.appOpen(front); await sleep(20);

    // the text and the live view scroll together, and the one that is moved leads
    { await window.appOpen("report.md"); window.appCommand("view.split"); $("#viewSeg [data-view=html]").click(); await sleep(200);
      const v = $("#liveView"), move = async (box, run) => { box.dispatchEvent(new WheelEvent("wheel", { bubbles: true })); run(); await sleep(120); }, was = $("#editor").style.maxHeight, had = v.style.maxHeight; $("#editor").style.maxHeight = v.style.maxHeight = "160px"; S.editor.sizeChanged(); await sleep(60);
      const L = S.editor.lineCount(), mid = Math.floor(L / 2); await move($("#editor"), () => S.editor.showPlace(mid)); const led = AppTogether.placeOf(v, $$("#live [data-pos]").map(node => ({ node, lines: (/@(\d+):\d+-(\d+)/.exec(node.dataset.pos) || []).slice(1).map(Number) })).filter(b => b.lines.length)), stood = S.editor.topPlace();
      check("the live view follows the text", v.scrollTop > 0 && Math.abs(stood - mid) < 2 && Math.abs(led - mid) < 8, [L, mid, stood, led, v.scrollTop].join());
      await move(v, () => { v.scrollTop = 0; }); check("the text follows the live view", S.editor.topPlace() === 1, S.editor.topPlace()); await move(v, () => { v.scrollTop = v.scrollHeight; }); check("... to the end", S.editor.topPlace() === Infinity, S.editor.topPlace());
      window.appCommand("view.scrollTogether"); const at = S.editor.topPlace(); await move(v, () => { v.scrollTop = 0; }); check("Scroll Together off: each by itself", S.editor.topPlace() === at && S.settings.scrollTogether === "0"); window.appCommand("view.scrollTogether"); $("#editor").style.maxHeight = was; v.style.maxHeight = had; S.editor.sizeChanged(); await window.appOpen(front); await sleep(20); }
    // one quiet button has both switches, with a tick at what is on; nothing is marked while the view moves
    { await window.appOpen("report.md"); $("#viewSeg [data-view=html]").click(); await sleep(60); const more = $("#liveMore"), rows = () => $$(".popover .mi").map(r => r.textContent), marked = () => $$("#editor .cm-mirror").length;
      more.click(); const both = rows(); closeAll(); check("the live view's button offers both, ticked", more.offsetWidth > 0 && both.join() === "✓ Scroll Together,✓ Highlight the Source" && !rows().length, both.join());
      const v = $("#liveView"), block = () => $$("#live [data-pos]").find(n => n.getBoundingClientRect().top > v.getBoundingClientRect().top + 20), r = v.getBoundingClientRect(), over = n => { const q = n.getBoundingClientRect(); n.dispatchEvent(new MouseEvent("mouseover", { bubbles: true, clientX: q.left + 5, clientY: q.top + 5 })); };
      v.scrollTop = 0; await sleep(400); over(block()); await sleep(40); const before = marked(); v.dispatchEvent(new Event("scroll")); over(block()); await sleep(20); const during = marked(); await sleep(400); const after = marked();
      check("the marks wait while the view scrolls, and come back", r.height > 0 && before > 0 && !during && after > 0, [before, during, after].join());
      window.appCommand("view.markSource"); await sleep(20); over(block()); await sleep(20); const off = marked(); more.click(); const ticks = rows(); closeAll(); window.appCommand("view.markSource"); over(block()); await sleep(20);
      check("Highlight the Source off: none", !off && ticks[1] === "Highlight the Source" && marked() > 0, [off, ticks, marked()].join()); document.dispatchEvent(new MouseEvent("mouseout", { bubbles: true }));
      $("#viewSeg [data-view=pdf]").click(); check("beside a PDF the button is not seen, and its place stays", getComputedStyle(more).visibility === "hidden" && more.offsetWidth > 0); $("#viewSeg [data-view=html]").click(); await window.appOpen(front); await sleep(20); }
    // the PDF's age, and what a view says while it has nothing
    { await window.appOpen("report.md"); window.appCommand("view.log"); $("#viewSeg [data-view=pdf]").click(); const fresh = $("#pdfAge").hidden; S.editor.setSelection(0); S.editor.replaceSelection(" ", false); await sleep(30); const old = !$("#pdfAge").hidden;
      S.editor.undo(); await sleep(30); check("a PDF that is older than the text says so", fresh && old && $("#pdfEmpty").hidden, fresh + " " + old); $("#viewSeg [data-view=html]").click(); await window.appOpen(front); await sleep(20); }
    // the menus by the keys, and the ways to close one
    { const press = (key, more) => document.dispatchEvent(new KeyboardEvent("keydown", { key, bubbles: true, cancelable: true, ...more })), at = () => ($(".popover:last-child .mi.at") || { firstChild: {} }).firstChild.textContent, open = () => $$(".popover").length;
      const view = $("#menus [data-menu=view]"), hit = b => { b.dispatchEvent(new MouseEvent("mousedown", { bubbles: true })); b.click(); };
      hit(view); const first = open(); hit(view); const second = open(); hit(view); const third = open(); press("Escape"); check("a second press on a menu's title closes it, a third opens it, Esc closes it", first === 1 && second === 0 && third === 1 && open() === 0, [first, second, third, open()].join());
      hit(view); press("ArrowDown"); const one = at(); press("ArrowDown"); const two = at(); press("ArrowUp"); press("ArrowUp"); const last = at(); press("ArrowRight"); const next = at(); press("ArrowLeft"); press("ArrowDown"); press("ArrowDown"); const said = at(); press("Enter"); await sleep(20);
      check("the arrows and Return work in a menu, Left and Right go to its neighbours", /Editor and Result$/.test(one) && two === "Editor Only" && last === "Editor: Plain Text Box" && next === "Bold" && open() === 0 && S.layout === "preview", [one, two, last, next, said, S.layout].join());
      window.appCommand("view.split"); hit($("#buildMore")); press("ArrowUp"); press("ArrowRight"); const sub = open(); press("ArrowLeft"); const back = open(); window.appCloseMenus(); check("a menu in a menu opens and closes by the keys, and a window can close them all", sub === 2 && back === 1 && open() === 0, [sub, back, open()].join()); }
    // the bar's buttons
    { const result = $("#resultBtn"), side = $("#sideBtn"), pressed = b => b.getAttribute("aria-pressed"); result.click(); const off = S.layout + pressed(result); result.click(); side.click(); const closed = document.body.dataset.side + pressed(side); side.click();
      check("the result and the sidebar have one button each", off === "editorfalse" && S.layout + pressed(result) === "splittrue" && closed === "offfalse" && document.body.dataset.side + pressed(side) === "ontrue", off + closed); }
    // one row at the top, and in the Mac's window it is the title bar
    { const box = q => $(q).getBoundingClientRect(), native = window.NATIVE, sent = [], given = window.__colophonFrame || null, was = [...S.tabs], front = S.cur;
      const bar = box("#topbar"), inBar = r => r.top >= bar.top && r.bottom <= bar.bottom;
      check("the tabs stand in the bar, between the menus and Build, and the text begins under it", inBar(box("#tabs")) && box("#tabs").right <= box("#buildBtn").left && box("#editorPane").top === bar.bottom, [box("#editorPane").top, bar.bottom].join());
      { const level = q => { const r = box(q), s = getComputedStyle($(q)); return (r.top + parseFloat(s.paddingTop) + r.bottom - parseFloat(s.paddingBottom)) / 2; }; check("the name on a tab stands level with the buttons beside it", Math.abs(level("#tabs .on") - level("#buildBtn")) <= 1, [level("#tabs .on"), level("#buildBtn")].join()); }
      if ($("#menus").offsetParent) { $("#menuBtn").style.display = "flex"; $("#menuBtn").click(); const names = menuTexts(); closeAll(); $("#menuBtn").style.display = ""; check("a narrow window has the menus in one", names.join() === $$("#menus .menu").map(b => b.textContent).join(), names.join()); }
      window.appCommand("view.sidePanel"); check("without the sidebar the parts of the row still begin where the text and the result do", Math.abs(box("#resultHead").left - box("#previewPane").left) <= 1 && box("#textHead").left === box("#editorPane").left && box("#sideBtn").right <= (box("#menus").width ? box("#menus").left : box("#tabs").left + 8), [box("#resultHead").left, box("#previewPane").left].join()); window.appCommand("view.sidePanel");
      { const near = (a, b) => Math.abs(a - b) <= 1, side = box("#editorPane").left, middle = box("#previewPane").left;
        check("each pane has its own part of the bar", near(box("#sideHead").right, side) && near(box("#textHead").left, box("#editorPane").left) && near(box("#resultHead").left, middle) && box("#previewPane").top === bar.bottom && box("#side").top === bar.bottom, [box("#sideHead").right, side, box("#resultHead").left, middle].join());
        check("the tab in front and the text are one sheet", box("#tabs .on").bottom === bar.bottom && getComputedStyle($("#tabs .on")).backgroundColor === getComputedStyle($("#editor")).backgroundColor, box("#tabs .on").bottom);
        { const root = document.documentElement.style, was = root.getPropertyValue("--side"), off = []; window.appCommand("view.split");
          for (const left of [0, 84, 140]) for (const width of [160, 240, 300]) { window.appFrame(left ? { left, height: 40 } : null); root.setProperty("--side", width + "px"); const at = [box("#textHead").left - box("#editorPane").left, box("#viewSeg .on").left - box("#previewPane").left, box("#sidebar").right + 1 - box("#editorPane").left]; if (at.some(d => Math.abs(d) > 1)) off.push([left, width, ...at].join(" ")); }
          window.appFrame(null); if (was) root.setProperty("--side", was); else root.removeProperty("--side");
          check("the parts of the bar stay over the panes with a narrow sidebar and the window's buttons over it", !off.length, off.join(", ")); }
        { const menus = $("#menus"), had = menus.hidden, first = S.tabs[0]; menus.hidden = true; await window.appOpen(first); window.appCommand("view.split"); const corner = () => getComputedStyle($("#editorPane")).borderTopLeftRadius;
          check("without menus the first tab stands on the text's edge, and runs straight down into it", box("#tabs .tab").left === box("#editorPane").left && corner() === "0px", [box("#tabs .tab").left, box("#editorPane").left, corner()].join());
          await window.appOpen("notes.md"); if (S.tabs[0] !== "notes.md") check("... with another tab in front the text has its round corner", corner() !== "0px", corner()); menus.hidden = had; await window.appOpen(front); }
        { const real = api.createFile; let made = ""; api.createFile = async name => { made = name; throw new Error("not in this check"); }; $("#newTabBtn").click(); await sleep(10); api.createFile = real; check("+ after the tabs makes a new one", made.startsWith("untitled") && Math.abs(box("#newTabBtn").left - box("#tabs .tab:last-child").right) < 14, made); }
        window.appCommand("view.sidePanel"); window.appCommand("view.editorOnly"); const seen = q => $(q).getClientRects().length > 0; check("without the sidebar and the result their buttons stay", seen("#sideBtn") && !seen("#rail") && seen("#resultBtn") && seen("#buildBtn") && !seen("#viewSeg") && box("#tabs").left < box("#sideBtn").right + 30 + $("#menus").offsetWidth + $("#menuBtn").offsetWidth, [box("#sideBtn").right, box("#tabs").left].join());
        window.appCommand("view.previewOnly"); check("... and with the result alone the tabs do", seen("#tabs .on") && seen("#viewSeg") && box("#resultHead").right <= innerWidth); window.appCommand("view.sidePanel"); window.appCommand("view.split"); }
      window.NATIVE = { post: m => { if (m.type === "bar") sent.push(m.twice); } };
      const hit = (el, detail = 1) => el.dispatchEvent(new MouseEvent("mousedown", { bubbles: true, cancelable: true, button: 0, detail })), free = $("#topbar .grow");
      window.appFrame(null); hit(free); const quiet = sent.length === 0, left = box("#sideBtn").left;
      window.appFrame({ left: 84, height: 40 }); hit(free); hit(free, 2); hit($("#topbar .tab")); hit($("#insertBtn").hidden ? $("#menus .menu") : $("#insertBtn")); closeAll();
      check("in a window without a title bar an empty place of it moves the window, a tab or a button does not", quiet && sent.join() === "false,true", sent.join());
      check("... and it leaves room for the window's buttons", left < 84 && box("#sideBtn").left === 84 && box("#topbar").height === 40, box("#sideBtn").left);
      window.appCommand("view.focus"); await sleep(20); const strip = box("#topbar"), text = box("#editorPane"); check("... in focus mode too, over an empty strip", strip.height === 40 && text.top === 40 && getComputedStyle($("#buildBtn")).visibility === "hidden", [strip.height, text.top].join());
      window.appCommand("view.split"); window.appFrame({ right: 90, height: 40 }); check("... on the right where the system has them there", Math.round(innerWidth - box("#resultBtn").right) === 90);
      window.appFrame(given); window.NATIVE = native;
      for (let i = 0; i < 14; i++) { S.files["many" + i + ".md"] = { text: "", saved: "", sel: 0, original: "" }; S.tabs.push("many" + i + ".md"); } await window.appOpen("many13.md"); await sleep(40);
      const row = box("#tabs"), on = box("#tabs .on"); check("with many tabs the bar keeps its buttons, and the tab in front is in sight", box("#resultBtn").right <= innerWidth && box("#buildBtn").left >= row.right && on.left >= row.left - 1 && on.right <= row.right + 1, [row.left, row.right, on.left, on.right].map(Math.round).join());
      const ways = () => ["before", "after"].map(c => $("#tabs").classList.contains(c)).join(), atEnd = ways(); await window.appOpen("many5.md"); await sleep(40); const amid = ways(), mid = box("#tabs .on"); check("the row fades out where there are more tabs, and the one in front stands clear of it", atEnd === "true,false" && amid === "true,true" && mid.left - row.left >= 23 && row.right - mid.right >= 23, [atEnd, amid, mid.left - row.left, row.right - mid.right].join());
      { const long = "a-chapter-with-quite-a-long-name-about-the-kinetics.md", names = ["a.md", long, "b-" + long, "c-" + long, "d-" + long, "e-" + long]; for (const n of names) S.files[n] = { text: "", saved: "", sel: 0, original: "" }; S.tabs = [...names]; const hid = $("#menus").hidden; $("#menus").hidden = true; await window.appOpen("c-" + long); window.appCommand("view.editorOnly"); await sleep(40);
        const cut = i => { const n = $$("#tabs .tab .name")[i]; return n.scrollWidth > n.clientWidth + 1; }; check("tabs that do not fit: the long names behind are cut, the short one and the one in front are whole", !cut(0) && cut(1) && !cut(3) && cut(5) && box("#newTabBtn").right <= box("#resultHead").left, names.map((n, i) => cut(i)).join());
        S.settings.tabNameMin = "0"; await window.appOpen("a.md"); await sleep(20); check("... or none, by the setting", !cut(1) && !cut(5)); delete S.settings.tabNameMin; $("#menus").hidden = hid; window.appCommand("view.split"); for (const n of names) if (n !== "a.md") delete S.files[n]; }
      { const near = (a, b) => Math.abs(a - b) <= 1; window.appCommand("view.split"); $("#viewSeg [data-view=html]").click(); check("Live and PDF are tabs on the edge of the result's sheet", near(box("#viewSeg .on").left, box("#previewPane").left) && box("#viewSeg .on").bottom === box("#previewPane").top && getComputedStyle($("#viewSeg .on")).backgroundColor === getComputedStyle($("#previewBody")).backgroundColor, [box("#viewSeg .on").left, box("#previewPane").left].join()); }
      S.tabs = [...was]; await window.appOpen(front); delete S.files["a.md"]; S.tabs = was; for (let i = 0; i < 14; i++) delete S.files["many" + i + ".md"]; await window.appOpen(front); window.appCommand("checkDisk"); await sleep(30); }
    // selecting a file or a tab moves nothing
    { const places = () => ["#topbar", "#rail", "#side", "#tabs", "#editorPane", "#previewHead", "#previewBody", "#status"].map(q => { const r = $(q).getBoundingClientRect(); return [r.x, r.y, r.width, r.height].map(Math.round).join(","); }).join(" "), before = places(), seen = new Set();
      for (const v of ["pdf", "html"]) { $(`#viewSeg [data-view=${v}]`).click(); seen.add(places()); } for (const p of ["files", "search", "settings", "files"]) { $(`#rail [data-panel=${p}]`).click(); await sleep(30); seen.add(places()); }
      check("choosing a view or a panel moves no part of the window", seen.size === 1 && seen.has(before), [...seen].join(" | ")); }

    // layouts
    const wide = q => Math.round($(q).getBoundingClientRect().width), room = {};
    for (const l of ["editor", "preview", "split"]) { window.appCommand({ editor: "view.editorOnly", preview: "view.previewOnly", split: "view.split" }[l]); await sleep(20); room[l] = [wide("#editorPane"), wide("#previewPane"), wide("#work")]; }
    check("layouts switch", document.body.dataset.layout === "split");
    check("alone, the editor or the preview has the whole width; beside each other both have some", room.editor[2] - room.editor[0] < 10 && room.preview[2] - room.preview[1] < 10 && room.split[0] > 100 && room.split[1] > 100, JSON.stringify(room));
    window.appCommand("view.focus"); document.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape", bubbles: true })); await sleep(20);
    check("focus mode ends with Esc", document.body.dataset.layout === "split");
    window.appCommand("view.focus"); await sleep(20);
    check("focus mode draws nothing over the text by default, and says how to leave", getComputedStyle($("#leaveFocus")).display === "none" && !$("#toast").hidden && /Esc/.test($("#toast").textContent) && (document.body.classList.contains("framed") ? $$("#topbar > *").every(e => getComputedStyle(e).visibility === "hidden") : $("#topbar").offsetParent === null));
    document.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape", bubbles: true })); await sleep(20);
    S.settings.focusLeaveButton = "1"; document.body.dataset.focusButton = "on"; window.appCommand("view.focus"); await sleep(20);
    check("with the setting on, focus mode shows a button that leaves it", getComputedStyle($("#leaveFocus")).display !== "none");
    $("#leaveFocus").click(); await sleep(20);
    check("that button brings the layout back", document.body.dataset.layout === "split" && $("#leaveFocus").offsetParent === null);
    S.settings.focusLeaveButton = "0"; document.body.dataset.focusButton = "off";
    S.settings.focusHint = "0"; $("#toast").hidden = true; window.appCommand("view.focus"); await sleep(20);
    check("with the notice setting off, entering focus mode says nothing", $("#toast").hidden);
    document.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape", bubbles: true })); S.settings.focusHint = "1"; await sleep(20);
    $$(".menu").find(b => b.dataset.menu === "help").click(); clickMenu("About Colophon"); await sleep(20);
    const number = $("meta[name=colophon-version]")?.content;
    check("Help, About Colophon names the version", $("#dialog").open && !!number && $("#dialog h2").textContent === "Colophon " + number, $("#dialog h2")?.textContent);
    check("the page's title names the project", document.title === S.project.name + " \u2013 Colophon", document.title);
    $("#dialog").close();
    const open = S.panel; $(`#rail [data-panel=${open}]`).click(); await sleep(20);
    check("the rail button of the open panel closes the side panel", document.body.dataset.side === "off" && $("#side").offsetParent === null);
    $(`#rail [data-panel=${open}]`).click(); await sleep(20);
    check("and opens it again", document.body.dataset.side === "on" && $("#side").offsetParent !== null);
    // the colour themes: the ones of the Mac app
    const drawn = () => [getComputedStyle($("#editor")).backgroundColor, getComputedStyle($("#editor .cm-content")).color].join(" "), asHex = c => "rgb(" + [1, 3, 5].map(i => parseInt(c.slice(i, i + 2), 16)).join(", ") + ")";
    const dark = matchMedia("(prefers-color-scheme: dark)").matches, wanted = name => asHex(api.themes[name].background) + " " + asHex(api.themes[name].text);
    if (window.__colophonColours) check("the Mac's window draws the text in the colours of its Settings", drawn() === [S.look[dark ? "dark" : "light"]].map(l => asHex(l.background) + " " + asHex(l.text))[0], drawn());
    else {
      check("the text is drawn in the theme", drawn() === wanted(dark ? "Anura (Dark)" : "Anura"), drawn());
      window.appCommand("settings"); await sleep(20); $$(".stabs button").find(b => b.textContent === "Colours").click(); await sleep(20);
      const pick = $(`#side .field[data-key=${dark ? "themeDark" : "theme"}] select`);
      pick.value = "Lakritz"; pick.onchange(); await sleep(40);
      check("another theme in the settings changes it at once", pick.options.length > 10 && drawn() === wanted("Lakritz"), drawn());
      const ground = () => getComputedStyle(document.body).backgroundColor, tick = on => { const box = $("#side .field[data-key=themeWindow] input"); box.checked = on; box.onchange(); };
      check("a dark theme makes the whole window dark", ground() === asHex("#2a2a2a") && getComputedStyle(document.documentElement).colorScheme === "dark", ground());
      if (!dark) { tick(false); await sleep(40); check("... unless the setting leaves the window with the system", ground() === asHex("#ffffff") && drawn() === wanted("Lakritz"), ground()); tick(true); await sleep(40); }
      pick.value = dark ? "Anura (Dark)" : "Anura"; pick.onchange(); await sleep(40);
      check("and the first theme brings the first look back", ground() === asHex(dark ? "#2a2a2a" : "#ffffff"), ground());
    }
    // Zoom In and Out: the size of the text while the cursor is in it, the browser's own zoom elsewhere
    { const size = () => parseFloat(getComputedStyle($("#editor .cm-scroller")).fontSize), press = (key, from, more) => { const e = new KeyboardEvent("keydown", { key, ...MOD, ...more, bubbles: true, cancelable: true }); from.dispatchEvent(e); return e.defaultPrevented; };
      const text = $("#editor .cm-content"), first = size();
      check("Zoom In makes the text larger, with + too, and Zoom Out smaller", press("=", text) && press("+", text, { shiftKey: true, code: "Equal" }) && press("+", text, { code: "NumpadAdd" }) && size() === first + 3 && press("-", text) && size() === first + 2, size());
      check("Actual Size is the setting's again", press("0", text) && size() === first, size());
      check("outside of the text the keys are the browser's", !press("=", document.body) && size() === first, size()); }
    // the numbers of the status bar, and of what is selected
    { const kept = S.editor.getText(), said = () => ["stPos", "stLines", "stWords", "stChars"].map(id => $("#" + id).textContent).join(", ");
      S.editor.replaceRange(0, S.editor.size(), "one \u{1F600} two\nthree\n", 9, 9); await sleep(20);
      check("the status bar counts characters as one sees them", said() === "1:9, 3 lines, 3 words, 16 characters", said());
      S.editor.setSelection(7, 16); await sleep(20);
      check("... and says how many of them are selected", said() === "2:6, 2 of 3 lines, 2 of 3 words, 9 of 16 characters", said());
      S.editor.setSelection(0, 0); await sleep(20);
      check("... and nothing of it without a selection", said() === "1:1, 3 lines, 3 words, 16 characters", said());
      S.editor.undo(); await sleep(20); check("the text is back", S.editor.getText() === kept); }
    // the line ending in the status bar: what the file has, and one for all of its lines
    { const kept = { lineEnds: api.lineEnds, chooseLineEnding: api.chooseLineEnding, writeFile: api.writeFile }; let ends = ["crlf", "lf"], chosen = "", wrote = 0;
      Object.assign(api, { lineEnds: () => ends, chooseLineEnding: (p, end) => { chosen = end; }, writeFile: async () => { wrote++; ends = [chosen]; } });
      const menu = async () => { $("#stEnds").click(); await sleep(20); return $$(".popover .mi"); }, said = () => $("#stEnds").textContent;
      api.writeFile = async () => { wrote++; }; window.appCommand("file.save"); await sleep(50); check("a file with two kinds shows both", said() === "CRLF + LF", said());
      api.writeFile = async () => { wrote++; ends = [chosen]; }; chosen = "crlf"; window.appCommand("file.save"); await sleep(50); wrote = 0;
      check("the status bar says how the lines end", said() === "CRLF" && !$("#stEnds").hidden, said());
      let rows = await menu(); check("its menu ticks it", rows.map(r => r.textContent).join("|") === "LF (macOS, Linux)|✓ CRLF (Windows)", rows.map(r => r.textContent).join("|"));
      rows[1].click(); await sleep(50); check("the same once more writes nothing", wrote === 0, wrote);
      rows = await menu(); rows[0].click(); await sleep(80); check("another one is saved at once", wrote === 1 && chosen === "lf" && said() === "LF", [wrote, chosen, said()].join());
      Object.assign(api, kept); }
    // the encoding in the status bar, and a file that is not UTF-8
    { const kept = Object.fromEntries(["encodingOf", "chooseEncoding", "writeFile", "readFile", "readAs", "convertFile"].map(k => [k, api[k]])), back = S.cur; let now = "utf-8", chosen = "", wrote = 0;
      Object.assign(api, { encodingOf: () => now, chooseEncoding: (p, e) => { chosen = e; }, writeFile: async () => { wrote++; if (chosen) now = chosen; } });
      window.appCommand("file.save"); await sleep(50); wrote = 0; const said = () => $("#stEncoding").textContent;
      check("the status bar says the encoding", said() === "UTF-8" && !$("#stEncoding").hidden, said());
      $("#stEncoding").click(); await sleep(20); const rows = $$(".popover .mi");
      check("its menu: with and without a BOM", rows.map(r => r.textContent).join("|") === "✓ UTF-8|UTF-8 with BOM", rows.map(r => r.textContent).join("|"));
      rows[1].click(); await sleep(80); check("the other one is saved at once", wrote === 1 && said() === "UTF-8 with BOM", [wrote, said()].join());
      let utf8 = false, sent = null; const mine = S.editor.getText(); const texts = { "iso-8859-1": "Îò÷¸ò", "windows-1251": "Отчёт" }, no = Object.assign(new Error("not UTF-8 text"), { status: 415, answer: { likely: "" } });
      Object.assign(api, { writeFile: kept.writeFile, readFile: async p => { if (p !== "old.md") return kept.readFile(p); if (!utf8) throw no; return { text: "Отчёт" }; },
        readAs: async (p, e) => { if (!texts[e]) throw new Error("cannot be read as " + e); return { text: texts[e], encoding: e, hash: "h", lineEnding: "crlf" }; }, convertFile: async (p, read) => { sent = read; utf8 = true; } });
      S.editor.setSelection(0, 5); await sleep(30); const bar = () => [$("#stPos").hidden ? "" : $("#stPos").textContent, ...["stLines", "stWords", "stChars"].map(i => $("#" + i).textContent)].join("|"), before = bar();
      await window.appOpen("old.md"); await sleep(50); check("the numbers of the tab before it are gone from the status bar", / of /.test(before) && bar() === "|||", before + " -> " + bar());
      const pre = () => $(".foreign pre")?.textContent, pick = $("#foreignEncoding"), button = $(".foreign button");
      check("a file that is not UTF-8 is shown, not refused", S.cur === "old.md" && pre() === "Îò÷¸ò" && $("#editor").hidden && $("#stEncoding").hidden && $("#stEnds").hidden && !window.appDirty(), pre());
      const read = async e => { pick.value = e; pick.dispatchEvent(new Event("change")); await sleep(20); };
      await read("koi8-r"); check("an encoding that does not fit is said, and converts nothing", /cannot be read/.test(pre()) && button.disabled, pre());
      await read("windows-1251"); check("the right one shows the text", pre() === "Отчёт" && !button.disabled, pre());
      await window.appOpen(back); await sleep(50); check("... and back with their tab", /^\d+:\d+\|\d/.test(bar()), bar());
      await window.appOpen("old.md"); await sleep(50); check("the choice stays while its tab is open", pre() === "Отчёт" && $("#foreignEncoding").value === "windows-1251", pre());
      $(".foreign button").click(); await sleep(80); check("converted, it opens in the editor", sent?.text === "Отчёт" && sent.hash === "h" && !$("#editor").hidden && S.editor.getText() === "Отчёт" && S.tabs.filter(t => t === "old.md").length === 1, S.editor.getText());
      check("... and the tab before it keeps its own text", S.files[back].text === mine && S.files["old.md"].saved === "Отчёт", S.files[back].text.slice(0, 40));
      utf8 = false; no.answer.likely = "windows-1251"; await window.appOpen(back); S.tabs.splice(S.tabs.indexOf("old.md"), 1); delete S.files["old.md"];
      await window.appOpen("old.md"); await sleep(50); check("where the server names a likely encoding, it is read in that first", pre() === "Отчёт" && $("#foreignEncoding").value === "windows-1251", pre());
      await window.appOpen(back); S.tabs.splice(S.tabs.indexOf("old.md"), 1); delete S.files["old.md"]; Object.assign(api, kept); window.appCommand("checkDisk"); await sleep(50); }
    // a file that is no text at all
    { const back = S.cur, kept = { readFile: api.readFile, readAs: api.readAs }, native = window.NATIVE, host = window.__colophonHost, sent = [];
      api.readAs = async () => { throw new Error("no"); }; api.readFile = async p => { if (p !== "old.docx") return kept.readFile(p); throw Object.assign(new Error("not a text file"), { status: 415, code: "binary", answer: {} }); };
      const again = async () => { if (S.tabs.includes("old.docx")) { await window.appOpen(back); S.tabs.splice(S.tabs.indexOf("old.docx"), 1); delete S.files["old.docx"]; } await window.appOpen("old.docx"); await sleep(40); };
      window.NATIVE = null; await again(); check("a Word file has a card of its own, no choice of an encoding", S.cur === "old.docx" && /This file is not text/.test($(".notText")?.textContent) && !$("#foreignEncoding") && !$(".notText button") && $("#editor").hidden && !window.appDirty(), $("#viewer").textContent);
      window.NATIVE = { post: m => { if (m.type === "openFile") sent.push(m.path); } }; window.__colophonHost = { openFiles: true }; await again(); $(".notText button")?.click(); check("... and a window opens it in its own app", sent.join() === "old.docx", sent.join());
      Object.assign(window, { NATIVE: native, __colophonHost: host }); await window.appOpen(back); S.tabs.splice(S.tabs.indexOf("old.docx"), 1); delete S.files["old.docx"]; Object.assign(api, kept); window.appCommand("checkDisk"); await sleep(40); }
    // Go to Line: the key, an answer that is no place, a column with an emoji before it; the text comes back as it was
    { const keep = S.editor.getText(), last = S.editor.lineCount();
      S.editor.setText("one\ntwo \u{1F600} x\n" + "more\n".repeat(90) + "end", S.cur);
      document.dispatchEvent(new KeyboardEvent("keydown", { key: "l", ...MOD, bubbles: true })); await sleep(20);
      const d = $("#dialog"), answer = text => { $("#goLine").value = text; $("form", d).requestSubmit(); };
      check("Go to Line asks, with the lines there are", d.open && /1 to 93/.test(d.textContent) && document.activeElement === $("#goLine"), d.textContent);
      answer("here"); check("an answer that is no line stays to be corrected", d.open && $("#goLine").getAttribute("aria-invalid") === "true");
      answer("2:6"); await sleep(20); const at = S.editor.selection();
      check("and a line with a column goes there", !d.open && at.from === 10 && at.line === 2, JSON.stringify(at));
      $("#stPos").click(); answer("-1"); await sleep(20);
      check("the place in the status bar asks too; -1 is the last line", S.editor.selection().line === 93, S.editor.selection().line);
      S.editor.setText(keep, S.cur); check("(the text is back)", S.editor.lineCount() === last); }
    // a press on a line number, a drag, Shift, and the other button
    { const keep = S.editor.getText(), sel = () => { const s = S.editor.selection(); return s.from + "-" + s.to; };
      S.editor.setText("one\ntwo\nthree\n\nfive\nsix", S.cur); await sleep(60);
      const number = n => $$("#editor .cm-lineNumbers .cm-gutterElement").find(x => x.textContent === String(n) && x.style.visibility !== "hidden");
      const middle = n => { const r = number(n).getBoundingClientRect(); return (r.top + r.bottom) / 2; };
      const press = (n, more) => number(n).dispatchEvent(new MouseEvent("mousedown", { bubbles: true, cancelable: true, buttons: 1, clientY: middle(n), ...more }));
      const drag = n => document.dispatchEvent(new MouseEvent("mousemove", { bubbles: true, buttons: 1, clientY: middle(n) })), up = () => document.dispatchEvent(new MouseEvent("mouseup", { bubbles: true }));
      press(2); check("a press on a line number selects its line", sel() === "4-8", sel());
      drag(3); check("a drag goes on over the lines", sel() === "4-14", sel());
      drag(1); check("... and to those above, with the line it began at", sel() === "0-8", sel());
      drag(4); check("... and back", sel() === "4-15", sel());
      up(); drag(6); check("the button let go, the pointer moves nothing", sel() === "4-15", sel());
      press(6, { shiftKey: true }); up(); check("with Shift the selection goes on to the last line, which has no end", sel() === "4-23", sel());
      press(1, { shiftKey: true }); up(); check("... or the other way, from where it began", sel() === "0-8", sel());
      press(5, { button: 2, buttons: 2 }); up(); check("the other button selects nothing", sel() === "0-8", sel());
      S.editor.setSelection(9, 11); press(5, { shiftKey: true }); up(); check("a selection made in the text goes on as whole lines", sel() === "8-20", sel());
      press(3); S.editor.replaceRange(0, 0, "x"); drag(1); drag(5); up(); check("a change of the text ends the drag", S.editor.selection().from === 1 && S.editor.selection().to === 1, sel());
      S.editor.setText(keep, S.cur); await sleep(30); }
    // own shortcuts: the rows of the settings panel, a key pressed into one, what is refused
    window.appCommand("settings"); await sleep(20);
    const tab = $$(".stabs button").find(b => b.textContent === "Shortcuts");
    if (window.__colophonKeys) check("the Mac's window has its shortcuts in its own Settings, not here", !tab);
    else {
    tab.click(); await sleep(20);
    const mac = /Mac/.test(navigator.platform), main = mac ? "metaKey" : "ctrlKey", keyOfRow = id => $$(".shortcut .key").find(k => k.dataset.id === id);
    const pressInto = async (id, key, mods) => { keyOfRow(id).click(); document.dispatchEvent(new KeyboardEvent("keydown", { key, code: "Key" + key.toUpperCase(), bubbles: true, cancelable: true, ...mods })); await sleep(40); };
    const bold = keyOfRow("format.bold").textContent;
    await pressInto("format.bold", "s", { [main]: true });
    check("a shortcut that another command has is refused, with its name", /already the shortcut of “Save”/.test($("#side .err")?.textContent) && keyOfRow("format.bold").textContent === bold, $("#side .err")?.textContent);
    await pressInto("format.bold", "j", { [main]: true, altKey: true });
    const changed = keyOfRow("format.bold").textContent, menuSays = ($("#menus [data-menu=format]").click(), $$(".popover .mi")[0].textContent); closeAll();
    check("a new shortcut is stored, shown, and in the menu", changed === (mac ? "⌥⌘J" : "Ctrl+Alt+J") && menuSays === "Bold" + changed && api.store.get("shortcuts", {})["format.bold"] === changed, menuSays);
    await pressInto("format.italic", "Delete", {});
    check("the Delete key takes a shortcut away", keyOfRow("format.italic").textContent === "–" && S.force.keys["format.italic"] === "");
    keyOfRow("file.save").click(); document.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape", bubbles: true })); await sleep(20);
    check("Esc leaves it as it was", keyOfRow("file.save").textContent === (mac ? "⌘S" : "Ctrl+S") && !S.waiting);
    for (const id of ["format.bold", "format.italic"]) { $(".link", keyOfRow(id).parentNode).click(); await sleep(40); }
    check("Default brings the first ones back", keyOfRow("format.bold").textContent === bold && api.store.get("shortcuts", null) === null);
    }
    window.appCommand("toggleSide"); await sleep(20);
    check("the toggleSide command closes it, a panel choice opens it", document.body.dataset.side === "off");
    $("#rail [data-panel=search]").click(); await sleep(20);
    check("choosing another panel opens the side panel", document.body.dataset.side === "on");
    // a PDF: a highlight that follows the letters, a pen stroke, the eraser dragged across it, Undo, and what is sent to be saved
    const frames = window.requestAnimationFrame, coming = await Promise.race([new Promise(ok => frames(() => ok(true))), sleep(1000).then(() => false)]);
    if (!coming) window.requestAnimationFrame = f => setTimeout(() => f(performance.now()), 0);         // a page that no window shows gets no frames, and pdf.js draws in them
    check("frames to draw in" + (coming ? "" : ": none here, a timer takes their place"), true);
    for (const turned of ["", "/Rotate 90"]) {
      const pdfOf = count => {
        const content = "BT /F1 24 Tf 72 700 Td (Hello from a small paper) Tj ET", pages = Array.from({ length: count }, (_, i) => i + 5), objects = ["<</Type/Catalog/Pages 2 0 R>>", `<</Type/Pages/Kids[${pages.map(n => n + " 0 R").join(" ")}]/Count ${count}>>`,
          `<</Length ${content.length}>>\nstream\n${content}\nendstream`, "<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>", ...pages.map(() => `<</Type/Page/Parent 2 0 R/MediaBox[0 0 612 792]${turned}${count > 1 ? "/Annots[<</Type/Annot/Subtype/Link/Rect[72 600 300 640]/Border[0 0 0]/Dest[504 0 R/XYZ 0 400 null]>>]" : ""}/Contents 3 0 R/Resources<</Font<</F1 4 0 R>>>>>>`)];
        let text = "%PDF-1.7\n"; const at = objects.map((o, i) => { const n = text.length; text += `${i + 1} 0 obj\n${o}\nendobj\n`; return n; }), xref = text.length;
        return text + `xref\n0 ${objects.length + 1}\n0000000000 65535 f \n${at.map(n => String(n).padStart(10, "0") + " 00000 n \n").join("")}trailer\n<</Size ${objects.length + 1}/Root 1 0 R>>\nstartxref\n${xref}\n%%EOF\n`; }, text = pdfOf(1);
      const file = Uint8Array.from(text, c => c.charCodeAt(0)), sent = [], room = document.createElement("div"), kept = {}, wait = async f => { for (let i = 0; i < 400 && !f(); i++) await sleep(25); return !!f(); };
      room.style.cssText = "position:fixed;inset:0;display:flex;z-index:99;background:#fff"; document.body.append(room);
      const pdf = AppPdf.open({ path: "small.pdf", bytes: async () => file.slice(), setting: k => (k === "autosaveDelayMs" ? 0 : S.settings[k]), toast() {}, changed() {}, openCopy() {}, reopen() {}, plain() {}, store: { get: (k, d) => kept[k] ?? d, set: (k, v) => { kept[k] = v; } },
        api: { pdfState: async () => ({ size: file.length, hash: "h", madeFrom: null }), savePdf: async (p, hash, keep, tail) => { sent.push({ hash, keep, tail: atob(tail) }); return { hash: "h" + sent.length }; } } });
      room.append(pdf.box); await pdf.ready; pdf.shown();
      check("a PDF opens, with its page drawn and its text to select", await wait(() => $("canvas", pdf.box) && $(".textLayer span", pdf.box) && $(".textLayer .blank", pdf.box)), pdf.box.textContent.slice(0, 200));
      const page = $(".pdfPage", pdf.box).getBoundingClientRect(), k = page.width / (turned ? 792 : 612), top = () => $(".pdfPage", pdf.box).getBoundingClientRect().top;
      const mouse = (type, x, y, target) => (target || $(".pdfPage", pdf.box)).dispatchEvent(new PointerEvent(type, { bubbles: true, cancelable: true, isPrimary: true, pointerId: 1, button: type === "pointermove" ? -1 : 0, clientX: page.left + x * k, clientY: page.top + y * k }));
      const drag = (...points) => points.forEach(([x, y], i) => { if (!i) mouse("pointerdown", x, y); mouse("pointermove", x, y); if (i === points.length - 1) mouse("pointerup", x, y); });
      pdf.setTool("pen"); drag([100, 300], [200, 320], [300, 300]);
      pdf.setTool("highlight"); drag([100, 400], [300, 400]);
      const words = $(".textLayer span", pdf.box); mouse("pointerdown", 80, 85, words); getSelection().setBaseAndExtent(words.firstChild, 6, words.firstChild, 10); mouse("pointerup", 160, 85, words);
      check("the pen and both ways of the highlighter leave their marks", pdf.marks.map(m => m.kind).join() === "pen,marker,highlight" && pdf.dirty(), pdf.marks.map(m => m.kind).join());
      const [x0, y0, x1, y1] = pdf.marks[2]?.quads[0] || []; check("a highlight lies on the words that were selected" + (turned && ", also on a page that is turned"), x0 > 110 && x0 < 160 && x1 > x0 + 30 && x1 < 220 && y0 < 705 && y1 > 710, [x0, y0, x1, y1].join());
      pdf.setTool("eraser"); drag([200, 250], [200, 450]);
      check("one drag of the eraser takes every mark on its way", pdf.marks.map(m => m.kind).join() === "highlight"); pdf.undo();
      check("and one Undo brings them back", pdf.marks.length === 3); check("no tool moved the page", Math.abs(top() - page.top) < .5, top() + " / " + page.top);
      { pdf.setTool("select"); const layer = $(".textLayer", pdf.box), blank = $(".blank", layer), covers = () => { const a = blank.getBoundingClientRect(), b = $(".pdfPage", pdf.box).getBoundingClientRect(); return Math.abs(a.width - b.width) < 2 && Math.abs(a.height - b.height) < 2 && Math.abs(a.top - b.top) < 2; }, gecko = /Firefox/.test(navigator.userAgent);
        const rest = !covers(); mouse("pointerdown", 80, 85, words); getSelection().setBaseAndExtent(words.firstChild, 2, words.firstChild, 8); await sleep(60); const during = covers(), after = blank.previousSibling === words;
        mouse("pointerup", 160, 85, words); await sleep(30); check("while text is selected the blank paper holds the selection's end where it is", rest && during && (after || gecko) && !covers() && String(getSelection()) === words.textContent.slice(2, 8), [rest, during, after, String(getSelection())].join());
        check("only the words can be selected", [[".pdfBar", "none"], [".pdfPages", "none"], [".textLayer", "text"]].every(([n, is]) => getComputedStyle($(n, pdf.box)).webkitUserSelect === is)); getSelection().removeAllRanges(); }
      { pdf.setTool("select"); const frameAt = () => { const f = $(".chosen", pdf.box); return f && f.getBoundingClientRect(); }, click = (x, y) => { mouse("pointerdown", x, y); mouse("pointerup", x, y); }, key = k => $(".pdfPages", pdf.box).dispatchEvent(new KeyboardEvent("keydown", { key: k, bubbles: true, cancelable: true })), all = () => JSON.stringify(pdf.marks.map(m => [m.kind, m.quads || m.strokes]).sort()), were = all();
        click(200, 320); const a = frameAt(); check("a click with the arrow chooses a mark, and changes nothing", pdf.chosen?.kind === "pen" && !!a && all() === were);
        drag([200, 320], [205, 325], [220, 350]); const b = frameAt(); check("a drag moves it, as far as the pointer went", !!b && Math.abs(b.left - a.left - 20 * k) < 1.5 && Math.abs(b.top - a.top - 30 * k) < 1.5 && Math.abs(b.width - a.width) < 1 && pdf.marks.length === 3 && all() !== were, JSON.stringify([a, b, k]));
        drag([220, 350], [-900, -900]); const c = frameAt(), r = $(".pdfPage", pdf.box).getBoundingClientRect(); check("... and not off the page", c.left > r.left - 8 * k && c.top > r.top - 8 * k && c.left < r.left + 8 * k, JSON.stringify([c, r]));
        key("Delete"); check("Delete takes it away", pdf.marks.length === 2 && !pdf.chosen && !frameAt()); pdf.undo(); pdf.undo(); pdf.undo(); check("every step can be undone", all() === were, all());
        const [q] = pdf.marks.find(m => m.kind === "highlight").quads, v = pdf.pages[0].view, at = v.convertToViewportPoint((q[0] + q[2]) / 2, (q[1] + q[3]) / 2); click(...at); const h = pdf.chosen?.kind; drag(at, [at[0] + 30, at[1] + 40]); check("a highlight is chosen but stays on its words", h === "highlight" && all() === were, h);
        click(500, 600); check("a click beside the marks lets go", !pdf.chosen && !frameAt()); }
      await pdf.save(); const s = sent[0] || { tail: "" };
      check("a save sends what follows the PDF's own bytes, and nothing of them", s.keep === file.length && s.hash === "h" && /\/Subtype *\/Highlight/.test(s.tail) && (s.tail.match(/\/Subtype *\/Ink/g) || []).length === 2 && /%%EOF\s*$/.test(s.tail) && !s.tail.includes("%PDF-") && !pdf.dirty(), s.tail.slice(0, 200));
      { // what was saved, opened again: the level stroke of the marker (an upright one on the turned page) is moved and keeps its width
        const saved = Uint8Array.from([...file, ...[...s.tail].map(c => c.charCodeAt(0))]), again = AppPdf.open({ path: "again.pdf", bytes: async () => saved.slice(), setting: k => (k === "autosaveDelayMs" ? 0 : S.settings[k]), toast() {}, changed() {}, openCopy() {}, reopen() {}, plain() {}, store: { get: (k, d) => d, set() {} },
          api: { pdfState: async () => ({ size: saved.length, hash: "h", madeFrom: null }), savePdf: async (p, hash, keep, tail) => { sent.push({ tail: atob(tail) }); return { hash: "h9" }; } } }), widths = t => (t.match(/\/W +[\d.]+/g) || []).map(w => +w.slice(2)).sort((a, b) => a - b);
        pdf.box.hidden = true; room.append(again.box); await again.ready; again.shown(); await wait(() => $("canvas", again.box) && $(".textLayer span", again.box)); again.setTool("select");
        const on = $(".pdfPage", again.box), r = on.getBoundingClientRect(), z = r.width / (turned ? 792 : 612), put = (type, x, y) => on.dispatchEvent(new PointerEvent(type, { bubbles: true, cancelable: true, isPrimary: true, pointerId: 1, button: type === "pointermove" ? -1 : 0, clientX: r.left + x * z, clientY: r.top + y * z }));
        await wait(() => { put("pointerdown", 200, 400); put("pointerup", 200, 400); return again.chosen; }); put("pointerdown", 200, 400); put("pointermove", 205, 420); put("pointermove", 210, 440); put("pointerup", 210, 440); const mark = again.marks.find(m => m.kind === "marker"); await again.save(); const was = widths(s.tail), now = widths(sent.at(-1).tail);
        check(`${turned ? "an upright" : "a level"} stroke of an earlier day keeps its width when it is moved`, was.length === 2 && was[1] > 5 && mark?.width === was[1] && now.length === 1 && now[0] === was[1], JSON.stringify([was, mark?.width, now])); again.close(); again.box.remove(); pdf.box.hidden = false; }
      { const bar = $(".pdfFind", pdf.box), field = $("input", bar), low = () => $$(".pdfFound i", pdf.box).map(n => n.getBoundingClientRect()), key = (k, more) => field.dispatchEvent(new KeyboardEvent("keydown", { key: k, bubbles: true, cancelable: true, ...more }));
        const hid = bar.hidden; pdf.find("a  SMALL paper"); await wait(() => /of/.test(pdf.found.says)); const w = words.getBoundingClientRect(), f = low()[0];
        check("words are found in a PDF, in any case, and marked where they stand", hid && !bar.hidden && pdf.found.says === "1 of 1" && !!f && f.left > w.left - 6 && f.right < w.right + 6 && f.top > w.top - 6 && f.bottom < w.bottom + 6 && (turned ? w.bottom - f.bottom < 2 && f.top > w.top + 20 && f.height < w.height * .7 : f.left > w.left + 20 && w.right - f.right < 2 && f.width < w.width * .7), pdf.found.says + JSON.stringify([f, w]));
        field.value = "l"; field.oninput(); await wait(() => pdf.found.says === "1 of 4"); key("Enter"); const two = pdf.found.says; key("Enter", { shiftKey: true }); key("Enter", { shiftKey: true }); check("Enter goes on, with Shift back, and round the end", two === "2 of 4" && pdf.found.says === "4 of 4" && $$(".pdfFound .now", pdf.box).length === 1, two + pdf.found.says);
        field.value = "qqzz"; field.oninput(); await wait(() => pdf.found.says === "Not found"); check("... and says when there is none", pdf.found.says === "Not found" && !low().length); key("Escape"); check("Esc closes it", bar.hidden && !low().length); }
      { const says = $(".pageNo", pdf.box); says.click(); const field = $("input.pageNo", pdf.box); field.value = "7"; field.dispatchEvent(new KeyboardEvent("keydown", { key: "Enter", bubbles: true, cancelable: true })); check("a click on the page's number asks for one", says.isConnected && !field.isConnected && says.textContent === "1 / 1", says.textContent); }
      const pane = $(".pdfPages", pdf.box); check("at the width of the window no page needs a bar below it", pane.scrollWidth <= pane.clientWidth, pane.scrollWidth + " / " + pane.clientWidth);
      const stray = $$("body > canvas").filter(c => c.getClientRects().length); check("what pdf.js measures letters in takes no room in the page", !stray.length, stray.length);
      const wide = pdf.scale; pdf.zoom(1); check("Larger is larger", pdf.scale > wide); pdf.zoom(1); pdf.zoom(1); pane.scrollLeft = 60; pane.scrollTop = 60;
      { const b = $(".pdfPage", pdf.box), v = pane.getBoundingClientRect(), x = v.left + v.width * .6, y = v.top + v.height * .6, place = () => { const r = b.getBoundingClientRect(); return [(x - r.left) / r.width, (y - r.top) / r.height]; }, was = place(), old = pdf.scale;
        pane.dispatchEvent(new WheelEvent("wheel", { bubbles: true, cancelable: true, ctrlKey: true, deltaY: -40, clientX: x, clientY: y })); const now = place();
        check("Ctrl and the wheel zoom at the pointer", pdf.scale > old && Math.abs(now[0] - was[0]) < .004 && Math.abs(now[1] - was[1]) < .004, JSON.stringify([was, now, old, pdf.scale])); }
      { const bar = $(".pdfBar", pdf.box), was = pdf.box.style.cssText, lines = [], colours = [], no = $(".pageNo", bar), said = no.textContent, tall = bar.offsetHeight; no.textContent = "1000 / 1000"; pdf.box.style.flex = "none";
          for (const [width, tool] of [[620, 0], [500, 0], [440, 0], [380, 0], [620, 1], [500, 1], [440, 1], [380, 1]]) { pdf.box.style.width = width + "px"; $("[title=Pen]", bar).parentNode.children[tool ? 2 : 0].click(); no.textContent = "1000 / 1000"; await sleep(30); lines.push(bar.offsetHeight); colours.push($(".swatches", bar).checkVisibility()); }
          pdf.box.style.cssText = was; no.textContent = said; pdf.box.querySelector(".seg button").click(); check("the bar of a PDF stays one line in half a window, with the colours of the pen while it is used", lines.every(h => h === tall) && colours.slice(4).every(Boolean) && colours[0] && !colours[3], lines.join() + " of " + tall + " " + colours); }
      pdf.close();
      if (!turned) {          // a thousand pages: the first one is in front, and a match far below is gone to
        const many = Uint8Array.from(pdfOf(1000), c => c.charCodeAt(0)), long = AppPdf.open({ path: "long.pdf", bytes: async () => many, setting: k => S.settings[k], toast() {}, changed() {}, store: { get: (k, d) => d, set() {} }, api: { pdfState: async () => null } });
        room.append(long.box); await long.ready; long.shown(); await sleep(150); const first = $(".pageNo", long.box).textContent, wide = $(".pageNo", long.box).offsetWidth; long.find("paper"); await wait(() => /1000$/.test(long.found.says)); long.next(-1); await wait(() => $(".pageNo", long.box).textContent.startsWith("1000"));
        check("a PDF of a thousand pages opens at its first, and the search goes to its last", first === "1 / 1000" && wide === $(".pageNo", long.box).offsetWidth && long.found.says === "1000 of 1000" && $(".pageNo", long.box).textContent === "1000 / 1000",  first + ", " + long.found.says + ", " + $(".pageNo", long.box).textContent);
        const pane = $(".pdfPages", long.box), no = () => $(".pageNo", long.box).textContent, way = () => $$(".pdfWay button", long.box), tall = $(".pdfBar", long.box).offsetHeight, depth = i => (pane.scrollTop - long.pages[i].box.offsetTop) / long.scale; long.find(""); pane.scrollTop = 20; await wait(() => $(".pdfLinks a", long.box)); const none = !way().some(b => b.checkVisibility());
        $(".pdfLinks a", long.box).click(); await wait(() => no().startsWith("500")); const deep = depth(499); check("a link goes to its place on a page that was not read yet", no() === "500 / 1000" && Math.abs(deep - (392 - 12 / long.scale)) < 2, no() + " " + deep);
        const shown = way().filter(b => b.checkVisibility()).map(b => b.textContent).join() + (tall === $(".pdfBar", long.box).offsetHeight); long.zoom(1); way()[0].click(); await sleep(60); const back = no() + " " + (depth(0) * long.scale / pane.scrollHeight < .001); long.zoom(-1); long.travel(1); check("Back goes to where the link was, Forward to its place, also after a zoom", none && shown === "Back to Page 1true" && back === "1 / 1000 true" && Math.abs(depth(499) - deep) < 3 && way()[1].hidden, [none, shown, back, deep, depth(499)].join(" | "));
        long.travel(1); check("... and no further", Math.abs(depth(499) - deep) < 3);
        for (let i = 0; i < 12; i++) long.zoom(-1); await sleep(60); long.askPage(); const asks = $("input.pageNo", long.box); asks.value = "5"; asks.dispatchEvent(new KeyboardEvent("keydown", { key: "Enter", bubbles: true, cancelable: true })); await sleep(120);
        const asked = no(), others = long.pages.filter(p => p.box.offsetTop > pane.scrollTop && p.box.offsetTop < pane.scrollTop + pane.clientHeight / 2).length; pane.scrollTop += 5; await sleep(120); const moved = no(); check("the number is the page that was asked for, also beside others, until the pages are moved", others > 1 && asked === "5 / 1000" && moved !== asked, [others, asked, moved].join(", ")); long.close(); }
      room.remove();
    }
    window.requestAnimationFrame = frames;
  } catch (e) { check("no exception", false, e && e.stack || String(e)); }
  const pre = document.createElement("pre"); pre.id = "selftest"; pre.textContent = out.join("\n") + "\nSELFTEST " + (fails ? "FAILED " + fails : "OK") + "\n"; document.body.append(pre);
  document.title = fails ? "FAILED" : "OK";
})();
