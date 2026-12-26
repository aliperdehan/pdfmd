// The page. It holds no logic of pdfmd's: it asks api.js, draws, and inserts text. Everything a person can do here is also a pdfmd command
// (the Export dialog shows the command), so a script or an agent can do the same without this page.
(function () {
  "use strict";
  const $ = (s, r = document) => r.querySelector(s);
  const $$ = (s, r = document) => [...r.querySelectorAll(s)];
  const el = (tag, props = {}, ...kids) => { const e = Object.assign(document.createElement(tag), props); kids.flat().forEach(k => e.append(k)); return e; };
  const MAC = /Mac|iPhone|iPad/.test(navigator.platform);
  // The menus and the keys are commands.json's, shared with the Mac app (S.commands); js/keys.js reads and writes the keys.
  const titleOf = id => S.commands.commands[id].title;
  const keyOf = id => S.force.keys[id] || "";
  // The keys in force: the table's, with a person's own (`own`: command -> written key). The Mac's window gives its own ones (`__colophonKeys`, `appKeys`);
  // elsewhere they are the page's setting `shortcuts`.
  const keyIds = () => S.commands.menus.flatMap(m => m.items).filter(id => id in COMMANDS && !(ABSENT[id] && ABSENT[id]()));
  const shell = () => (window.__colophonHost && window.__colophonHost.openFolderLabel ? { "file.openFolder": window.__colophonHost.openFolderLabel } : {});     // the Windows shell's own setting
  const force = own => AppKeys.inForce(S.commands.commands, keyIds(), { ...own, ...shell() }, MAC);
  function useKeys(own) { S.own = own; S.force = force(own); S.keys = pageKeys(); }
  const browserKeeps = key => !window.NATIVE && /^(ctrl|meta|ctrl\+shift|shift\+meta)\+([NTW]|Tab)$/.test(key);      // a browser never hands these over
  const keyLabel = id => (browserKeeps(keyOf(id)) ? "" : AppKeys.label(keyOf(id), MAC));
  const PLATFORM = "browser";    // the platform this page runs as: rows whose `platforms` lack it are hidden (the Mac app would say "macos")

  const S = { project: null, files: {}, tabs: [], cur: null, panel: "files", layout: "split", view: "html", settings: {}, schema: [], exports: [],
              engine: "", editor: null, renderTimer: 0, renderedFor: "", building: false, historyLane: "edits", sideTab: "General", searchQ: "",
              left: Object.create(null), edits: 0, pdf: null, notes: Object.create(null), heads: Object.create(null), asks: {} };      // where the caret was in the files that were closed

  // ---------- small helpers ----------------------------------------------------------------------------------------------------
  function toast(msg, ms = 2600) { const t = $("#toast"); t.textContent = msg; t.hidden = false; clearTimeout(toast.t); toast.t = setTimeout(() => (t.hidden = true), ms); }
  const setting = k => S.settings[k];
  const flag = k => setting(k) === "1";
  const num = k => +setting(k);
  const file = () => S.files[S.cur];
  // An open file. While it is typed in its text stays in the editor (`ahead`) and is taken out, as one string, when somebody asks for it: with a big file that is too slow for every key.
  const opened = f => { let text = f.text; return Object.defineProperty({ ...f, ahead: false }, "text", { enumerable: true, get() { if (this.ahead) this.text = S.editor.getText(); return text; }, set(t) { text = t; this.ahead = false; } }); };
  const isDirty = f => f.ahead && S.editor.size() !== f.saved.length || f.text !== f.saved;
  const lineStarts = text => { const a = [0]; for (let i = 0; i < text.length; i++) if (text[i] === "\n") a.push(i + 1); return a; };

  // ---------- menus: one component for every dropdown, nested ones included ("a dropdown in a dropdown") -------------------------
  // By the keys too: the arrows, Return, Esc. `opener` is the button the menu hangs on: pressed again it closes it, and in the row of menus Left and Right (and the pointer) go to the next one.
  let pops = [], opener = null, closedBy = null;
  const icon = name => el("i", { className: "i i-" + name });
  function closePops(from = 0) { pops.splice(from).forEach(p => p.remove()); if (!from && opener) { opener.setAttribute("aria-expanded", "false"); opener = null; } }
  // `beside`: the row a nested menu belongs to. Without room at its right the menu opens at its left, and with none there either below the row: over the row it would take the click.
  function showMenu(items, x, y, level = 0, beside = null) {
    closePops(level);
    const box = el("div", { className: "popover" }); box.setAttribute("role", "menu");
    for (const it of items) {
      if (it === "-") { box.append(el("hr")); continue; }
      if (it.head) { box.append(el("div", { className: "head" }, it.head)); continue; }
      const row = el("div", { className: "mi" + (it.sub ? " sub" : "") + (it.off ? " off" : "") }, el("span", {}, (it.check ? "✓ " : "") + it.label), it.sub ? icon("right") : it.keys ? el("span", { className: "keys" }, it.keys) : "");
      row.setAttribute("role", "menuitem");
      const open = () => { const r = row.getBoundingClientRect(); return showMenu(it.sub, r.right - 2, r.top - 4, level + 1, r); };
      row.addEventListener("mouseenter", () => { closePops(level + 1); mark(box, row); if (it.sub) open(); });
      row.addEventListener("click", e => { e.stopPropagation(); if (it.sub) { mark(open()); return; } closePops(); it.run && it.run(); });
      box.append(row);
    }
    document.body.append(box); pops[level] = box;
    const r = box.getBoundingClientRect();
    if (beside && x + r.width > innerWidth - 6) { if (beside.left + 2 - r.width >= 4) x = beside.left + 2 - r.width; else y = beside.bottom; }
    box.style.left = Math.max(4, Math.min(x, innerWidth - r.width - 6)) + "px";
    box.style.top = Math.max(4, Math.min(y, innerHeight - r.height - 6)) + "px";
    return box;
  }
  // the row the keys are on: the given one, else the first
  function mark(box, row) { const rows = $$(".mi:not(.off)", box); rows.forEach(r => r.classList.remove("at")); row = row || rows[0]; if (row) { row.classList.add("at"); row.scrollIntoView({ block: "nearest" }); } }
  function menuKey(e) {
    const level = pops.length - 1, box = pops[level], rows = $$(".mi:not(.off)", box), at = rows.findIndex(r => r.classList.contains("at")), bar = opener && opener.dataset.menu ? $$("#menus .menu") : [];
    const beside = d => { if (bar.length) { bar[(bar.indexOf(opener) + d + bar.length) % bar.length].click(); mark(pops[0]); } };
    if (e.key === "Escape") { const b = opener; closePops(level); if (!level) (b && b.isConnected && b === document.activeElement ? b : S.editor).focus(); }
    else if (!rows.length) return false;
    else if (e.key === "ArrowDown") mark(box, rows[(at + 1) % rows.length]);
    else if (e.key === "ArrowUp") mark(box, rows[at < 1 ? rows.length - 1 : at - 1]);
    else if (e.key === "ArrowRight") { if (at >= 0 && rows[at].classList.contains("sub")) rows[at].click(); else beside(1); }
    else if (e.key === "ArrowLeft") { if (level) closePops(level); else beside(-1); }
    else if (e.key === "Enter" || e.key === " ") { if (at >= 0) rows[at].click(); }
    else return false;
    return true;
  }
  function showAt(anchor, items) {
    if (closedBy === anchor) { closedBy = null; return null; }              // the press that closed it was on its own button
    const r = anchor.getBoundingClientRect(), box = showMenu(items, r.left, r.bottom + 2);
    opener = anchor; anchor.setAttribute("aria-expanded", "true");
    return box;
  }
  document.addEventListener("mousedown", e => {
    closedBy = null;
    if (pops.length && !(e.target.closest && e.target.closest(".popover"))) { if (opener && opener.contains(e.target)) closedBy = opener; closePops(); }
  });
  window.addEventListener("blur", () => closePops());
  window.appCloseMenus = () => closePops();          // for a window that draws a bar of its own: the page gets no press from there

  // ---------- the editor, switchable ------------------------------------------------------------------------------------------
  function mountEditor(initial) {
    const kind = setting("editorKind");
    S.editor = createEditor(kind, $("#editor"), initial || "");
    S.editor.onChange(onEdit);
    S.editor.onSelection(onSelection);
    S.editor.onScroll(() => S.together?.textScrolled());
    setIndent(); sizeText(); spaceText(); setPairs();
    if (!S.find) S.find = AppFindBar($("#find"), { editor: () => S.editor, readable: () => !!file() && !file().view, num, label: keyLabel });
    S.editor.outside?.onChange(() => { renderNotice(); reportState(); saveSoon(); });
    applySyntax(S.cur);
  }
  // The syntax of a file: the table's `extensions` decide (a file no syntax claims is Markdown); the engine is the editor component's (syntax/engine.js).
  function applySyntax(path) {
    if (S.syntaxes && window.AppSyntax) S.editor.setSyntax(S.syntaxes, window.AppSyntax.syntaxFor(S.syntaxes, path || "x.md"));
  }
  // The text of an open file in the editor. A text the editor does not know yet starts without colours, so the syntax goes with it every time.
  function showText(path) { S.editor.setText(S.files[path].text, path); applySyntax(path); }
  // A file's text as an editor holds it: every kind of line break is one character there (the server keeps the file's own). A file that is only opened is no change then.
  const asText = text => text.replace(/\r\n?/g, "\n");
  function switchEditorKind(kind) {
    const waiting = kind !== "codemirror" && S.tabs.find(p => outsideOf(p).both);       // the plain box cannot show the other program's version of a line
    if (waiting) { S.settings.editorKind = "codemirror"; api.setSetting("editorKind", "codemirror"); toast("First choose between your lines and the other program's in " + waiting, 4500); return; }
    S.settings.editorKind = kind; api.setSetting("editorKind", kind);
    for (const p of S.tabs) S.files[p].anew = null;                                    // the offer is the other editor's
    mountEditor(""); if (file() && !file().view) showText(S.cur);          // by its name: what the disk or an undo does next is done to this file's text
    S.find?.shown(); onSelection(S.editor.selection()); reportState(); toast("Editor: " + (kind === "codemirror" ? "CodeMirror 6" : "plain text box") + " (same contract)");
  }

  // The text's colours (js/colours.js): by the page's own settings, or, in the Mac's window, as its Settings window has them (`__colophonColours`, `appColours`).
  function colourText(look) {
    if (!S.syntaxes) return;
    S.look = look || S.look;
    const both = S.look || { light: AppColours.resolve(S.syntaxes, api.themes, setting, false), dark: AppColours.resolve(S.syntaxes, api.themes, setting, true) };
    const css = AppColours.css(S.syntaxes, both) + (S.fileIcons ? " " + AppFileIcons.css(S.fileIcons, setting, S.look?.files) : ""); AppLook.use(both);
    let style = $("#syntaxColours"); if (!style) document.head.append(style = el("style", { id: "syntaxColours" }));
    style.textContent = css;
  }

  // ---------- tabs and files --------------------------------------------------------------------------------------------------
  // What a file is, by the project's own listing (the core says it by extension), else by its name.
  const kindOf = path => (S.project.tree.find(n => n.name === path) || {}).kind || (/\.(png|jpe?g|gif|svg|webp)$/i.test(path) ? "image" : /\.pdf$/i.test(path) ? "pdf" : "text");
  // A picture or a PDF is shown, not edited: the viewer takes the editor's place (the editor keeps the text of the tab it was on).
  async function showViewer(path, kind) {
    const v = $("#viewer"), editor = $("#editor");
    v.hidden = !path; editor.hidden = !!path;
    if (!path) return;
    v.textContent = ""; v.className = kind === "pdf" ? "pdf" : "";
    if (kind === "foreign") { await showForeign(path, v); return; }
    if (kind === "binary") { showBinary(path, v); return; }
    const url = await api.rawUrl(path);
    if (path !== S.cur) return;                  // another tab was chosen meanwhile
    if (url && kind === "pdf" && !S.files[path].plain) { const pdf = S.files[path].pdf || openPdf(path, url); v.append(pdf.box); pdf.shown(); return; }
    if (!url) v.append(el("div", { className: "dim" }, "This file is shown only in the app with a project folder (the demo has no " + (kind === "pdf" ? "PDF" : "picture") + ")."));
    else v.append(kind === "image" ? el("img", { src: url, alt: path }) : el("iframe", { src: url, title: path }));
  }
  // The page's own viewer (js/pdfview.js), kept with its tab: its marks can be undone as long as the tab is open. Not enumerable: a checkpoint is JSON.
  function openPdf(path, url) {
    const f = S.files[path], again = plain => { f.pdf?.close(); f.pdf = null; f.plain = plain; if (S.cur === path) showViewer(path, "pdf"); };
    Object.defineProperty(f, "pdf", { configurable: true, enumerable: false, writable: true, value: AppPdf.open({ path, api, setting, toast, store: api.store,
      bytes: async () => { const r = await fetch(url, { credentials: "same-origin", cache: "no-store" }); if (!r.ok) throw new Error((await r.json().catch(() => ({}))).error || "the server answered " + r.status); return new Uint8Array(await r.arrayBuffer()); },
      changed: () => { if (S.files[path] === f) renderTabs(); }, openCopy: p => openFile(p).catch(e => toast(e.message)), reopen: () => again(false), plain: () => again(true) }) });
    return f.pdf;
  }
  const pdfHere = () => file()?.pdf || null, unsavedMarks = p => !!S.files[p]?.pdf?.dirty();
  // A Word file, an archive: no text in any encoding. A window can hand it to its own app; a page in a browser cannot.
  const opensFiles = () => !!window.NATIVE && (!window.__colophonHost || !!window.__colophonHost.openFiles);
  function showBinary(path, v) {
    const open = el("button", { type: "button", className: "btn", textContent: "Open in Its Own App", onclick: () => window.NATIVE.post({ type: "openFile", path }) });
    v.append(el("div", { className: "notText" }, el("b", {}, path.split("/").pop()), el("span", {}, "This file is not text, so it cannot be shown or edited here." + (opensFiles() ? "" : " Open it in its own app.")), opensFiles() ? open : ""));
  }
  // A file that is not UTF-8 is shown as it reads in an encoding, not in the editor: pdfmd builds UTF-8 text only, so it can be converted here.
  async function showForeign(path, v) {
    const f = S.files[path], names = setting("encodings").split(",").map(s => s.trim()).filter(Boolean); if (!names.includes(f.encoding)) names.unshift(f.encoding);
    const pick = el("select", { id: "foreignEncoding" }, ...names.map(n => el("option", { value: n, textContent: n }))), text = el("pre", { tabIndex: 0 }), convert = el("button", { type: "button", className: "btn", textContent: "Convert to UTF-8" });
    let read = null;
    // Without a file in front: the editor still holds the text of the tab before, and openFile would keep that as this file's.
    const openAsText = async () => { if (S.cur !== path) return; delete S.files[path]; S.cur = null; await openFile(path); };
    const look = async () => {
      convert.disabled = true; read = null;
      try { read = await api.readAs(path, f.encoding = pick.value); } catch (e) { text.textContent = e.message; text.className = "dim"; return; }
      if (/^utf-8/.test(read.encoding)) { await openAsText(); return; }        // another program has converted it
      text.textContent = read.text; text.className = ""; convert.disabled = false;
    };
    pick.value = f.encoding; pick.addEventListener("change", look);
    convert.addEventListener("click", async () => {
      convert.disabled = true;
      try { await api.convertFile(path, read); } catch (e) { toast("Not converted: " + e.message, 4500); await look(); return; }
      toast(path + " is UTF-8 now"); await openAsText();
    });
    v.append(el("div", { className: "foreign" }, el("div", {}, el("label", {}, path + " is not UTF-8 text. Read as ", pick), convert), text));
    await look();
  }
  // Another program has just written it: the list of files is asked for again.
  function listAnew(path) { if (S.project.treeTruncated == null && !S.project.tree.some(n => n.name === path)) api.project().then(p => { S.project = p; showMain(); }, () => {}); }
  async function openFile(path, line) {
    let kind = S.files[path]?.view || kindOf(path), likely = "";
    if (!S.files[path] && kind !== "image" && kind !== "pdf") {
      try { const text = asText((await api.readFile(path)).text); S.files[path] = opened({ text, saved: text, sel: Math.min(S.left[path] || 0, text.length), original: text }); }
      catch (e) { if (e.status !== 415 || !api.readAs) throw e; kind = e.code === "binary" ? "binary" : "foreign"; likely = e.answer?.likely; }
    }
    if (["image", "pdf", "foreign", "binary"].includes(kind)) {
      if (S.cur && S.files[S.cur] && !S.files[S.cur].view) { S.files[S.cur].text = S.editor.getText(); S.files[S.cur].sel = S.editor.selection().from; }
      S.files[path] = S.files[path] || { view: kind, text: "", saved: "", sel: 0, original: "", ...(kind === "foreign" ? { encoding: likely || "iso-8859-1" } : {}) };
      if (!S.tabs.includes(path)) S.tabs.push(path);
      S.cur = path; S.find?.shown(); showCounts(); await showViewer(path, kind); renderTabs(); renderSide(); refreshAll(); listAnew(path);
      return;
    }
    await showViewer(null);          // after the read: a file that is refused leaves the window as it was
    if (S.cur && S.files[S.cur] && !S.files[S.cur].view) { S.files[S.cur].text = S.editor.getText(); S.files[S.cur].sel = S.editor.selection().from; }
    if (!S.tabs.includes(path)) S.tabs.push(path);
    S.cur = path;
    showText(path);
    S.editor.setSelection(S.files[path].sel || 0);
    if (line) S.editor.scrollTo(line);
    S.find?.shown();
    renderTabs(); renderSide(); refreshAll(); S.editor.focus();
    learnWhole(path).then(findPdf); listAnew(path);
  }
  async function newFile() {      // a new empty file as a new tab of the project (the native command T)
    let n = 1, name = "untitled.md"; while (S.files[name] || S.project.tree.some(t => t.name === name)) name = "untitled-" + (++n) + ".md";
    await api.createFile(name);
    S.project = await api.project();
    showProjectStart();
    await openFile(name);
  }

  function showProjectStart() {
    $("#noFile").hidden = !!S.cur || !S.project.tree.length;
    $("#projectEmpty").hidden = S.project.tree.length !== 0;
    const candidates = S.project.main ? [] : (S.project.mainCandidates || []);
    $("#projectTie").hidden = !candidates.length;
    $("#mainCandidates").replaceChildren(...candidates.map(path => el("option", {value: path, textContent: path})));
  }
  async function chooseMain() {
    const path = $("#mainCandidates").value;
    if (!path) return;
    try {
      S.project = await api.chooseMain(path);
      showProjectStart();
      await openFile(path);
    } catch (e) {
      S.project = await api.project().catch(() => S.project);
      showProjectStart();
      toast(e.message);
    }
  }
  // The main document can be pinned: any document of the folder, remembered for the folder. A second time on the pinned one takes the pin away.
  async function pinMain(path = S.cur) {
    if (!path || !isDocument(path)) { toast("Open a document first: " + DOCUMENTS); return; }
    const off = S.project.mainPinned && S.project.main === path;
    try { S.project = await api.chooseMain(off ? null : path); } catch (e) { toast(e.message); return; }
    toast(off ? "No pin: the main document is " + (S.project.main || "not chosen") : path + " is the main document of this folder"); showMain();
  }
  function showMain() { showProjectStart(); if (S.sideOpen && S.panel === "files") renderSide(); buildHint(); reportState(); tellLost(); findPdf(); }
  function tellLost() { const lost = S.project.mainPinLost || ""; if (lost && lost !== S.toldLost) toast(lost + " was pinned as the main document and is not there any more" + (S.project.main ? ": " + S.project.main + " is it now" : "")); S.toldLost = lost; }
  // `told`: the click was on the notice that the file is gone, which says that its text is only here.
  async function closeTab(path, told = false) {
    const f = S.files[path];
    if (f?.closing) return;
    if (f && !f.view) {
      f.closing = true;
      try { if (!await mayClose(path, f, told)) return; } finally { f.closing = false; }
      if (S.files[path] !== f) return;            // the server was replaced meanwhile: the tab holds another copy, which was not asked about
      S.left[path] = path === S.cur ? S.editor.selection().from : f.sel;
    }
    if (f?.pdf) {
      f.closing = true;
      try { if (!await f.pdf.save() && !confirm(path + " has marks that are not saved. Close it anyway?")) return; } finally { f.closing = false; }
      if (S.files[path] !== f) return;
      f.pdf.close();
    }
    S.editor.forgetDocument(path);
    delete S.files[path];                         // the next open reads it again
    S.tabs = S.tabs.filter(p => p !== path);
    if (S.cur === path) { S.cur = null; if (S.tabs.length) openFile(S.tabs[S.tabs.length - 1]); else { S.editor.setText("", null); renderTabs(); refreshAll(); renderSide(); $("#live").textContent = ""; banner(""); } }
    else renderTabs();
  }
  // What the pause in the typing would save is saved, and what is left is asked about. Nothing is dropped before the last answer: until then the tab may stay.
  async function mayClose(path, f, told) {
    for (let agreed = [];;) {
      while (f.saving) await new Promise(r => setTimeout(r, 20));
      if (path === S.cur) f.text = S.editor.getText();
      // the other program's lines are nowhere but in this tab
      if (unseen(path, agreed) && !confirm("You and another program changed the same lines of " + path + ". Close it with your lines? The other program's are lost.")) return false;
      agreed = waitingIn(path);
      if (!isDirty(f) || !(num("autosaveDelayMs") > 0)) break;
      if (!await writeTab(path, f, f.text, true) && !unseen(path, agreed)) break;       // else once more: something was typed meanwhile, or the save found lines that both changed
    }
    if (f.lost && !(told && !isDirty(f))) return confirm(path + LOST[f.lost] + "." + ONLY_HERE + " Close it anyway?");
    return f.lost || !isDirty(f) || confirm(path + " has changes that are not saved. Close it anyway?");
  }
  const waits = p => !!(S.files[p]?.conflict || S.files[p]?.lost || outsideOf(p).both);      // something about this file is left to the person
  const hostTabs = () => !!(window.__colophonHost && window.__colophonHost.tabs === true);     // the window draws the tabs (Windows, in its title bar); the list stays here
  function renderTabs() {
    const box = $("#tabs"), at = box.scrollLeft, least = num("tabNameMin"); box.textContent = ""; box.hidden = $("#newTabBtn").hidden = hostTabs();
    document.body.classList.toggle("first-tab", !box.hidden && $("#menus").hidden && !!S.cur && S.tabs[0] === S.cur);
    box.style.setProperty("--least", `calc(${least} * .85ch + 22px)`);          // .85: most letters are narrower than the figure that `ch` measures
    for (const p of S.tabs) {
      const f = S.files[p], on = p === S.cur;
      const tab = el("div", { className: "tab" + (on ? " on" : "") + (least > 0 && p.length > least ? " long" : ""), title: f.conflict ? p + " changed on disk" : p }, el("span", { className: "name" }, p), (f.view ? unsavedMarks(p) : isDirty(f)) ? el("span", { className: "dot" }, "●") : "", el("span", { className: "x", title: "Close" }, icon("close")));
      tab.dataset.path = p; tab.addEventListener("click", e => { if (e.target.closest(".x")) closeTab(p); else if (!on) openFile(p); });
      box.append(tab);
    }
    box.scrollLeft = at; const front = box.querySelector(".on");
    if (front && front.dataset.path !== renderTabs.front) { const b = box.getBoundingClientRect(), t = front.getBoundingClientRect(); box.scrollLeft += t.left < b.left ? t.left - b.left : Math.max(0, t.right - b.right + parseFloat(getComputedStyle(box).paddingRight)); }      // the tab that came to the front is seen
    renderTabs.front = front?.dataset.path;
    renderNotice();
    reportState();
    showEnds();
    keepTabs();
  }
  // The folder opens with the tabs it had (`reopenTabs`). The server remembers them, as a window's own store belongs to an address that is another one each time.
  function keepTabs() {
    if (S.tabsKept === undefined) return;                              // not before the last ones are back
    const now = JSON.stringify([S.tabs, S.cur]); if (now === S.tabsKept) return;
    S.tabsKept = now; api.keepTabs(S.tabs, S.cur).catch(() => {});       // an older server has no place for them
  }
  async function openLast() {
    const last = flag("reopenTabs") ? await api.lastTabs().catch(() => null) : null;
    await Promise.all((last?.open || []).map(async path => {
      const kind = kindOf(path), seen = kind === "image" || kind === "pdf";
      try { const text = seen ? "" : asText((await api.readFile(path)).text); S.files[path] = seen ? { view: kind, text, saved: text, sel: 0, original: text } : opened({ text, saved: text, sel: 0, original: text }); } catch { /* gone, or no text: it is left out */ }
    }));
    S.tabs = (last?.open || []).filter(path => S.files[path]);
    return S.tabs.includes(last?.front) ? last.front : S.tabs[0];
  }
  // A text that has no place yet (`pdfmd --serve-new`) is kept in a folder of its own. Its first save asks where it belongs: the native window has the system's
  // panel, has pdfmd copy the text and what was put in, and this window goes on there (appMoved).
  const homeless = () => !!S.project?.unsaved && (S.project.tree.some(t => !S.files[t.name]) || S.tabs.some(p => S.files[p]?.view || (p === S.cur ? S.editor.getText() : S.files[p].text).trim()));
  // What the panel proposes: the title of the text, without what no system takes in a file name (which is 255 bytes long at most).
  function proposedName(path, text) {
    const front = /^---\n([\s\S]*?)\n(?:---|\.\.\.)(?:\n|$)/.exec(text), titled = front && /^title:[ \t]*(\S.*)$/m.exec(front[1]), head = /^#[ \t]+(\S.*)$/m.exec(front ? text.slice(front[0].length) : text);
    let name = (titled || head || ["", ""])[1].replace(/^(["'])(.*)\1$/, "$2").replace(/[ \t]*\{[^{}]*\}[ \t]*$|[ \t]+#+$/g, "").replace(/[*_`$]/g, "").replace(/[<>:"/\\|?*\x00-\x1f]/g, "-").replace(/^[ .]+|[ .]+$/g, "");
    while (new TextEncoder().encode(name).length > 200) name = name.replace(/\s*\S*$/, "") || Array.from(name).slice(0, 50).join("");
    return name ? name + /\.[^.]*$|$/.exec(path)[0] : path;
  }
  function askPlace() {
    if (window.NATIVE) window.NATIVE.post({ type: "place" });
    else toast("This text has no place yet. It is kept in " + S.project.root + ".", 6000);
  }
  // The native window asks before its panel: everything is written to the folder first. {path, name}: the text the panel is about, or null when something could not be written.
  window.appPlace = async () => {
    await saveAll();
    if (!S.tabs.length || anyDirty()) return null;
    const path = file()?.view ? S.tabs.find(p => !S.files[p].view) || S.tabs[0] : S.cur;
    return { path, name: S.files[path].view ? path : proposedName(path, S.files[path].text) };
  };
  // The text, when it is all there is: a plain editor window can take it as it is. null: there are pictures or other files, which need a place.
  window.appOnlyText = async () => { await saveAll(); S.project = await api.project(); return S.tabs.length === 1 && !file().view && S.project.tree.length === 1 ? S.editor.getText() : null; };
  async function save() {
    if (S.project?.unsaved) { askPlace(); return; }
    const path = S.cur, f = file(); if (f?.pdf) { if (await f.pdf.save()) toast("Saved " + path); return; }
    if (!f || f.view) return;
    const text = f.text = S.editor.getText();
    if (!await writeTab(path, f, text)) { renderTabs(); return; }
    renderTabs(); toast("Saved " + path);
    if (path === S.cur && setting("renderMode") === "watch") renderLive(true);
  }

  // Saving never writes over what another program wrote: the server refuses it (409), the file's changes are merged into the tab, and it is saved again.
  // Not where the merge finds lines that both changed: nobody has seen the other version yet, so the notice comes first.
  // `quiet`: nobody asked for this save, so what goes wrong stands in the notice over the text and not in a message each time. One that is asked for waits for the one on its way.
  async function writeTab(path, f, text, quiet) {
    while (f.saving && !quiet) await new Promise(r => setTimeout(r, 20));
    if (f.saving || f.conflict) return false;
    f.saving = true;
    const seen = waitingIn(path), no = why => { if (!quiet) toast("Not saved: " + why, 4500); return false; };
    const failed = e => { f.unsaved = e.status ? e.message.replace(/\.$/, "") : "pdfmd's server does not answer"; return no(path + ": " + f.unsaved); };
    try {
      // it may be back; and a write that nobody answered may have arrived
      if ((f.lost || f.unsure) && await checkFileDisk(path, f, true) === null) return failed({});
      for (;;) {
        if (f.lost) return no(path + LOST[f.lost] + ".");
        if (f.conflict || unseen(path, seen)) return false;
        text = path === S.cur ? S.editor.getText() : f.text;
        try { await api.writeFile(path, text); f.saved = text; delete f.unsaved; delete f.unsure; mainStays(path); if (/\.tex$/i.test(path)) buildHint(); return true; } catch (e) {
          const version = JSON.stringify(api.fileVersion(path));
          if (!e.status) f.unsure = [...f.unsure || [], text];
          if (e.status === 409 || e.status === 404) await checkFileDisk(path, f, true);
          if (f.lost || f.conflict || unseen(path, seen)) continue;
          if (e.status !== 409 || JSON.stringify(api.fileVersion(path)) === version) return failed(e);
        }
      }
    } finally {
      f.saving = false;
    }
  }
  // A file that is gone, or no text any more. Nothing is written by itself then: whoever took it away may have meant it.
  const LOST = { gone: " is not on the disk any more: it was moved, renamed or deleted", noText: " is not UTF-8 text any more: another program changed it" }, ONLY_HERE = " Its text is only in this tab.";
  async function writeLost(path, f) {
    if (f.saving || !f.lost) return;
    const text = f.text = path === S.cur ? S.editor.getText() : f.text;
    f.saving = true;
    try {
      if (f.lost === "gone") await api.createFile(path, text, true);
      else try { await api.writeFile(path, text); } catch (e) {
        await checkFileDisk(path, f, true);       // after the refusal, which names the version: only what is no text at this look is written over, else the second write is refused too
        if (f.lost !== "noText" || !e.answer?.hash) throw e;
        api.restoreFileVersion(path, { ...api.fileVersion(path), mtime: e.answer.mtime, hash: e.answer.hash });
        await api.writeFile(path, text);
      }
      f.saved = text; delete f.lost; delete f.unsaved; delete f.unsure;
    } catch (e) {
      if (!e.status) f.unsure = [...f.unsure || [], text];
      await checkFileDisk(path, f, true);         // there is a file again: its text is merged now
      if (f.lost) toast("Not saved: " + path + ": " + e.message, 4500);
    } finally { f.saving = false; }
    renderTabs();
  }

  // After a pause in the typing every changed tab is saved. Not one with lines that wait for a choice: the other program's version of them is nowhere but in the tab.
  function saveSoon() {
    clearTimeout(S.saveTimer);
    const pause = num("autosaveDelayMs");
    if (pause > 0) S.saveTimer = setTimeout(autosave, pause);
  }
  async function autosave() {
    clearTimeout(S.saveTimer);
    if (document.body.inert || !(num("autosaveDelayMs") > 0)) return;
    if (S.editor.composing?.()) { saveSoon(); return; }                // a character is being composed: the text is not ready
    let wrote = false, failed = false;
    for (const p of [...S.tabs]) {
      const f = S.files[p]; if (!f || f.view) continue;
      const text = p === S.cur ? S.editor.getText() : f.text;
      if (text === f.saved) { delete f.unsaved; continue; }
      if (f.conflict || f.lost || outsideOf(p).both) continue;
      if (f.saving) { saveSoon(); continue; }
      f.text = text;
      if (await writeTab(p, f, text, true)) wrote = wrote || p === S.cur;
      else if (f.unsaved) failed = true;
    }
    if (failed && num("autosaveRetryMs") > 0) { clearTimeout(S.saveTimer); S.saveTimer = setTimeout(autosave, num("autosaveRetryMs")); }
    renderTabs();
    if (wrote && setting("renderMode") === "watch") renderLive(true);
  }
  window.addEventListener("blur", () => { if (S.project) { autosave(); if (num("autosaveDelayMs") > 0) saveMarks(); } });       // whoever works on the file next, a program too, finds the newest text

  // ---------- the live view: render modes, stale banner, the source <-> preview mirror ------------------------------------------
  function effectiveMode() {
    const m = setting("renderMode");
    if (m !== "auto") return m;
    return S.editor.lineCount() <= num("renderAutoMaxLines") ? "instant" : "watch";
  }
  function onEdit() {
    const f = file(); if (!f) return; f.ahead = true;
    S.edits++; showAge();
    f.anew = null;                                // the offer to put back a file that was written anew: it would take this edit out too
    renderTabs(); saveSoon(); S.find?.edited();
    countText();
    const mode = effectiveMode();
    if (mode === "instant") { clearTimeout(S.renderTimer); S.renderTimer = setTimeout(() => renderLive(), num("renderDelayMs")); }
    else banner(mode === "watch" ? "Live view follows the saved text (render: watch). Save to update it." : "Live view is older than the text (render: manual). " + keyLabel("view.reload") + " renders it.");
  }
  // The numbers in the status bar, of the text and of what is selected. Like the Mac's: a text of up to `statusSliceChars` characters is counted at once, a longer
  // one after a pause and in steps, so that no key waits; the last numbers stay until the new ones are there.
  const slice = () => num("statusSliceChars") > 0 ? num("statusSliceChars") : Infinity;
  function counting(timer, size, texts, done) {
    const step = slice(), total = { lines: 0, words: 0, characters: 0 }; let list = null, i = 0, at = 0, c = AppCounts.counter();
    const go = () => {
      for (list ??= texts(); i < list.length;) {
        at = c.add(list[i], at, step);
        if (at < list[i].length) { S[timer] = setTimeout(go, 0); return; }
        total.lines += AppCounts.lines(c, list[i]); total.words += c.words; total.characters += c.characters; i++; at = 0; c = AppCounts.counter();
      }
      done(total);
    };
    clearTimeout(S[timer]);
    if (size <= step) go(); else S[timer] = setTimeout(go, num("statusDelayMs"));
  }
  function countText() {
    const of = S.cur;
    if (S.counted && S.counted.of !== of) { S.counted = null; showCounts(); }       // the numbers of another file
    counting("countTimer", S.editor.size(), () => [file().text], n => { S.counted = { ...n, of }; showCounts(); });
    countSelection();
  }
  function countSelection() {
    const size = S.editor.selectedSize();
    if (!size) { clearTimeout(S.selectTimer); if (S.chosen) { S.chosen = null; showCounts(); } return; }
    counting("selectTimer", size, () => S.editor.selectedTexts(), n => { S.chosen = n; showCounts(); });
  }
  // How the lines of the file end. A choice in its menu is saved at once: the text in the editor has no line ends of its own.
  const ENDS = { lf: "LF (macOS, Linux)", crlf: "CRLF (Windows)" }, endsHere = () => (S.cur && !file()?.view && api.lineEnds ? api.lineEnds(S.cur) : []);
  function showEnds() { const ends = endsHere(); $("#stEnds").textContent = ends.map(e => e.toUpperCase()).join(" + "); $("#stEnds").hidden = !ends.length; showEncoding(); }
  const ENCODINGS = { "utf-8": "UTF-8", "utf-8-sig": "UTF-8 with BOM" }, encodingHere = () => (S.cur && !file()?.view && api.encodingOf ? api.encodingOf(S.cur) : "");
  function showEncoding() { const e = encodingHere(); $("#stEncoding").textContent = ENCODINGS[e] || e; $("#stEncoding").hidden = !e; }
  function encodingMenu(e) {
    const here = encodingHere();
    showAt(e.currentTarget, Object.entries(ENCODINGS).map(([name, label]) => ({ label, check: name === here, run: () => { if (name === here) return; api.chooseEncoding(S.cur, name); save(); } })));
  }
  function endsMenu(e) {
    const ends = endsHere();
    showAt(e.currentTarget, Object.entries(ENDS).map(([end, label]) => ({ label, check: ends.length === 1 && ends[0] === end, run: () => { if (ends.length === 1 && ends[0] === end) return; api.chooseLineEnding(S.cur, end); save(); } })));
  }
  function showCounts() {
    const shown = !file() || !!file().view;        // no file, a picture, a PDF or a file that is only shown: the editor still holds the tab before it
    $("#stPos").hidden = shown;
    const all = !shown && S.counted && { ...S.counted, lines: S.editor.lineCount() }, part = S.chosen, said = n => n.toLocaleString("en");
    for (const [id, key, one] of [["stLines", "lines", "line"], ["stWords", "words", "word"], ["stChars", "characters", "character"]])
      $("#" + id).textContent = all ? (part ? said(part[key]) + " of " : "") + said(all[key]) + " " + (all[key] === 1 ? one : key) : "";
  }
  function banner(msg) { const b = $("#liveBanner"); b.hidden = !msg; b.textContent = msg || ""; }
  // A CSV file's preview is its table (the same cells a document's `.csv` block would show); another file that is not Markdown has none.
  function renderOther(text) {
    const live = $("#live"); banner("");
    if (/\.csv$/i.test(S.cur)) {
      const rows = AppAttach.rows(text), table = el("table", { className: "csvview" });
      rows.forEach((r, i) => table.append(el("tr", {}, ...r.map(c => el(i === 0 ? "th" : "td", {}, c)))));
      live.textContent = ""; live.append(el("p", { className: "dim small" }, rows.length + " rows"), table);
    } else { live.textContent = ""; live.append(el("p", { className: "dim" }, isDocument(S.cur) ? "No live view of this kind of file: Build shows it as a PDF." : "No preview for this kind of file.")); }
    S.renderedFor = S.cur; S.lastHtml = live.innerHTML;
  }
  let asked = 0, drawn = 0;                       // live views asked for, and the newest that is on the screen
  async function renderLive(fromSave, force = false) {
    const f = file(); if (!f) return;
    if (f.view) { $("#liveWait").hidden = true; if (!S.renderedFor) $("#live").replaceChildren(el("p", { className: "dim" }, "The live view shows a document. Open one, and it appears here.")); return; }      // else the last document's stays
    const text = S.editor.getText();
    if (kindOf(S.cur) !== "markdown") { renderOther(text); return; }
    const unchanged = text === f.original, path = S.cur, turn = ++asked;
    const late = () => S.cur !== path || turn < drawn;      // another file is in front meanwhile, or a newer text of this one was quicker
    let html;
    try { html = await api.renderLive(path, text, unchanged, force); } catch (e) { if (!late()) { $("#liveWait").hidden = true; banner("The live view could not render: " + e.message + " (it shows the last render)"); } return; }
    if (late()) return;
    drawn = turn; $("#liveWait").hidden = true;
    const live = $("#live"), top = $("#liveView").scrollTop;
    const another = S.renderedFor !== path;
    live.innerHTML = html; $("#liveView").scrollTop = top; liveBlocks = null;
    const st = api.lastRender; banner(unchanged || st.live ? "" : `${st.kept} blocks are pandoc's own, ${st.rendered} edited block${st.rendered === 1 ? "" : "s"} from the stand-in renderer (the core renders those through pandoc too; math and citations show as typed here)`);
    S.renderedFor = S.cur; S.lastHtml = html;
    if (S.channel) S.channel.postMessage({ html });
    mirror(S.editor.selection());
    if (another) S.together?.followText();              // while one types the view stays where it is
  }
  let liveBlocks = null;                          // the blocks of the live view with their lines, worked out when they are first asked for
  const blocksNow = () => (liveBlocks = liveBlocks || $$("#live [data-pos]").map(node => ({ node, lines: blockLines(node) })).filter(b => b.lines));
  // The lines a block covers. Pandoc's end position of a list runs on to the start of the next block (past the blank line, a heading's line
  // included): so the end is cut at the next sibling's first line and the blank lines at its end are dropped.
  let split = { text: null, lines: [] };          // the lines of the text, worked out once per text: a long one has hundreds of blocks
  const linesOf = text => { if (split.text !== text) split = { text, lines: text.split("\n") }; return split.lines; };
  function blockLines(node) {
    const m = /@(\d+):\d+-(\d+):(\d+)$/.exec(node.getAttribute("data-pos") || ""); if (!m) return null;
    const a = +m[1], c = +m[2], d = +m[3];
    let end = d === 1 && c > a ? c - 1 : c;
    const next = node.nextElementSibling && /@(\d+):/.exec(node.nextElementSibling.getAttribute("data-pos") || "");
    if (next) end = Math.min(end, +next[1] - 1);
    const lines = linesOf(S.editor.getText());
    while (end > a && !(lines[end - 1] || "").trim()) end--;
    return [a, end];
  }
  function onSelection(sel) {
    $("#stPos").textContent = sel.line + ":" + (AppCounts.count(S.editor.slice(sel.start, sel.at)).characters + 1);
    countSelection(); S.find?.selected();
    S.together?.caretMoved(); mirror(sel);
  }
  // The blocks of the view that the selected lines belong to are marked.
  function mirror(sel) {
    $$("#live .mirror").forEach(n => n.classList.remove("mirror"));
    if (!flag("mirrorSource") || sel.from === sel.to) return;
    const starts = lineStarts(S.editor.getText());
    const lineOf = off => { let i = 0; while (i + 1 < starts.length && starts[i + 1] <= off) i++; return i + 1; };
    const a = lineOf(sel.from), b = lineOf(Math.max(sel.from, sel.to - 1));
    const hit = $$("#live [data-pos]").filter(n => { const r = blockLines(n); return r && r[0] <= b && r[1] >= a; });
    const leaves = hit.filter(n => !hit.some(o => o !== n && n.contains(o)));
    leaves.forEach(n => n.classList.add("mirror"));
    if (leaves[0]) { const v = $("#liveView"), r = leaves[0].getBoundingClientRect(), vr = v.getBoundingClientRect(); if (r.top < vr.top + 30 || r.bottom > vr.bottom - 30) v.scrollTop += r.top - vr.top - vr.height / 3; }
  }
  // the other way, only as a mark: the block under the pointer shows its lines in the source (decorate is part of the contract)
  document.addEventListener("mouseover", e => {
    if (!flag("mirrorSource") || !S.editor) return;
    const n = e.target.closest && e.target.closest("#live [data-pos]");
    if (!n) { S.editor.decorate([]); return; }
    const r = blockLines(n); if (!r) return;
    const starts = lineStarts(S.editor.getText()), end = i => (i < starts.length ? starts[i] - 1 : S.editor.getText().length);
    S.editor.decorate([{ from: starts[r[0] - 1], to: end(r[1]) }]);
  });
  document.addEventListener("mouseout", e => { if (!e.relatedTarget && S.editor) S.editor.decorate([]); });       // the pointer left the page, for the text beside it perhaps
  // a double click on a block puts the caret at its first line in the text
  document.addEventListener("dblclick", e => {
    const n = S.editor && e.target.closest && e.target.closest("#live [data-pos]"), r = n && blockLines(n);
    if (r) { S.editor.scrollTo(r[0]); S.editor.focus(); S.together?.rest(); }
  });

  // A link in the live view: a place on this page is scrolled to, a file of the project opens in its tab, a web address in another tab. Left alone, a browser would leave Colophon.
  async function followLink(e) {
    const a = e.target.closest && e.target.closest("#live a[href]"); if (!a || e.defaultPrevented || e.button) return;
    const href = a.getAttribute("href");
    if (/^(https?:|\/\/)/i.test(href)) { a.target = "_blank"; a.rel = "noopener"; return; }          // the browser's own way, in a tab beside this one (the Mac app hands it to the browser)
    if (/^mailto:/i.test(href)) return;
    e.preventDefault();
    const jump = id => { const n = id && document.getElementById(id); if (n && $("#live").contains(n)) n.scrollIntoView(); };
    if (href.startsWith("#")) { jump(decoded(href.slice(1))); return; }
    if (/^[a-z][a-z0-9+.-]*:/i.test(href)) { toast("This kind of link is not opened: " + href.split(":")[0] + ":"); return; }
    // beside this file first, then from the top of the folder: pandoc reads the parts of a document from there
    const seen = base => { const u = new URL(href, "http://project/" + base.split("/").map(encodeURIComponent).join("/")); return { path: decoded(u.pathname.slice(1)), place: decoded(u.hash.slice(1)) }; };
    const places = [seen(S.cur), seen("")];
    const find = () => places.find(t => S.project.tree.some(n => n.name === t.path));
    try {
      if (!find()) S.project = await api.project();                    // another program may have made it since
      const to = find() || (S.project.treeTruncated != null ? places[1] : null);        // a list that was cut short proves nothing
      if (!to) toast("Not in this folder: " + places[1].path); else if (to.path === S.cur) jump(to.place); else await (S.editor.openFile || openFile)(to.path);
    } catch (err) { toast("Could not open " + places[1].path + ": " + err.message); }
  }
  const decoded = s => { try { return decodeURIComponent(s); } catch { return s; } };
  document.addEventListener("click", followLink);

  // ---------- insert templates and symbols --------------------------------------------------------------------------------------
  // What Insert and Format put in stands in the command table, what they do to the text in js/insert.js.
  const setIndent = () => S.editor.setIndent(indent().width, indent().spaces, Math.min(100, Math.max(0, num("wrapIndent"))));
  // Zoom In, Zoom Out and Actual Size: how many pixels larger than the setting the text is, until the page is closed.
  const sizeText = (larger = S.larger) => { S.larger = Math.max(larger || 0, 1 - num("fontSize")); $("#editor").style.setProperty("--ed-size", num("fontSize") + S.larger + "px"); S.editor.sizeChanged(); };
  // What is marked at the caret (js/pairs.js).
  const setPairs = () => {
    $("#editor").style.setProperty("--ed-pair", Math.min(100, Math.max(0, num("pairMarkOpacity"))) + "%"); S.editor.setPairs({ brackets: flag("markBrackets"), words: flag("markSameWords"), limit: Math.max(0, num("bracketScanChars")) });
  };
  // The space beside the text, and the line between it and its numbers.
  const spaceText = () => {
    const css = $("#editor").style; css.setProperty("--ed-inset", Math.max(0, num("textInset")) + "px"); css.setProperty("--ed-numbers-edge", flag("lineNumberSeparator") ? "1px solid var(--line)" : "none"); S.editor.sizeChanged();
  };
  const indent = () => ({ width: Math.min(1000, Math.max(1, Math.floor(num("tabWidth")) || 1)), spaces: flag("tabSpaces") });
  function insert(id) {
    const ed = S.editor, sel = ed.selection(), again = S.last && S.last.id === id && S.last.file === S.cur ? S.last : null;
    const e = AppInsert.edit(S.commands.commands[id], ed.getText(), sel.from, sel.to, again, indent());
    if (e.put === ed.getText().slice(e.from, e.to)) return;                    // Shift Left at the edge
    ed.replaceRange(e.from, e.to, e.put, e.selFrom, e.selTo);
    S.last = e.last && { ...e.last, id, file: S.cur };
  }
  // Image and Table ask first (js/attach.js); the text's own templates in commands.json are for a window without the panel.
  function place(command, instead = false) {
    const ed = S.editor, sel = ed.selection(), text = ed.getText(), at = instead ? sel.from : sel.to, e = AppInsert.edit(command, text.slice(0, at) + text.slice(sel.to), at, at, null, indent());
    ed.replaceRange(at, sel.to, e.put, e.selFrom, e.selTo); S.last = null; ed.focus();
  }
  // [character, LaTeX]: the document stays ASCII-only by default (setting symbolInsert = ascii: `$\\alpha$`, or `\\alpha` when the cursor is already in math)
  const SYMBOLS = {
    Greek: [["\u03B1","\\alpha"],["\u03B2","\\beta"],["\u03B3","\\gamma"],["\u03B4","\\delta"],["\u03B5","\\varepsilon"],["\u03B6","\\zeta"],["\u03B7","\\eta"],["\u03B8","\\theta"],["\u03BB","\\lambda"],["\u03BC","\\mu"],["\u03BD","\\nu"],["\u03BE","\\xi"],["\u03C0","\\pi"],["\u03C1","\\rho"],["\u03C3","\\sigma"],["\u03C4","\\tau"],["\u03C6","\\varphi"],["\u03C7","\\chi"],["\u03C8","\\psi"],["\u03C9","\\omega"],["\u0394","\\Delta"],["\u0398","\\Theta"],["\u039B","\\Lambda"],["\u03A0","\\Pi"],["\u03A3","\\Sigma"],["\u03A6","\\Phi"],["\u03A8","\\Psi"],["\u03A9","\\Omega"]],
    Math: [["\u00B1","\\pm"],["\u00D7","\\times"],["\u00F7","\\div"],["\u2212","-"],["\u2260","\\neq"],["\u2248","\\approx"],["\u2261","\\equiv"],["\u2264","\\leq"],["\u2265","\\geq"],["\u221E","\\infty"],["\u221A","\\sqrt{}"],["\u2211","\\sum"],["\u220F","\\prod"],["\u222B","\\int"],["\u2202","\\partial"],["\u2207","\\nabla"],["\u2208","\\in"],["\u2282","\\subset"],["\u222A","\\cup"],["\u2229","\\cap"],["\u2200","\\forall"],["\u2203","\\exists"],["\u2192","\\to"],["\u21D2","\\Rightarrow"],["\u21C4","\\rightleftarrows"]],
    Chemistry: [["\u00B0","^\\circ"],["\u2022","\\cdot"],["\u2032","^\\prime"],["\u2033","^{\\prime\\prime}"],["\u212B","\\text{\\AA}"],["\u21CC","\\rightleftharpoons"],["\u2191","\\uparrow"],["\u2193","\\downarrow"],["\u207A","^+"],["\u207B","^-"],["\u2070","^0"],["\u00B9","^1"],["\u00B2","^2"],["\u00B3","^3"],["\u2074","^4"],["\u2080","_0"],["\u2081","_1"],["\u2082","_2"],["\u2083","_3"],["\u2084","_4"],["\u2085","_5"],["\u2086","_6"],["\u2087","_7"]],
  };
  // is the cursor inside $...$ or $$...$$ of its paragraph?
  function inMath(text, at) {
    const para = text.slice(text.lastIndexOf("\n\n", at - 1) + 1, at), display = (para.match(/\$\$/g) || []).length;
    return display % 2 === 1 || (para.replace(/\$\$/g, "").match(/(?<!\\)\$/g) || []).length % 2 === 1;
  }
  function putSymbol([ch, tex]) {
    if (setting("symbolInsert") === "unicode") { S.editor.replaceSelection(ch, false); return; }
    const text = S.editor.getText(), sel = S.editor.selection(), next = text[sel.to] || "";
    const body = tex + (/[A-Za-z]$/.test(tex) && /[A-Za-z0-9]/.test(next) ? " " : "");
    const put = inMath(text, sel.from) ? body : "$" + tex + "$";
    S.editor.replaceRange(sel.from, sel.to, put, sel.from + put.length - (tex.endsWith("{}") && !put.endsWith("$") ? 1 : tex.endsWith("{}") ? 2 : 0));
  }
  function symbolsPicker(anchor) {
    if (!S.cur || file().view) return;
    closePops();
    const box = el("div", { className: "popover" });
    const mode = el("div", { className: "seg", style: "margin:2px 2px 4px" });
    const paint = () => { mode.textContent = ""; for (const [v, label, tip] of [["ascii", "ASCII (LaTeX)", "inserts $\\alpha$: the document stays plain ASCII"], ["unicode", "Unicode", "inserts the character itself"]])
      mode.append(el("button", { className: setting("symbolInsert") === v ? "on" : "", textContent: label, title: tip, onclick: async () => { S.settings.symbolInsert = v; await api.setSetting("symbolInsert", v); paint(); } })); };
    paint(); box.append(mode);
    for (const [name, pairs] of Object.entries(SYMBOLS)) {
      box.append(el("div", { className: "head" }, name));
      const grid = el("div", { className: "symgrid" });
      for (const pair of pairs) grid.append(el("button", { textContent: pair[0], title: pair[1] + "   U+" + pair[0].codePointAt(0).toString(16).toUpperCase(), onclick: () => { putSymbol(pair); closePops(); S.editor.focus(); } }));
      box.append(grid);
    }
    document.body.append(box); pops[0] = box;
    const r = anchor.getBoundingClientRect(); box.style.left = r.left + "px"; box.style.top = r.bottom + 2 + "px";
  }
  // ---------- export, build -----------------------------------------------------------------------------------------------------
  function exportTree() {
    const root = []; const by = new Map([["", root]]);
    for (const f of S.exports) {
      let key = "", list = root;
      for (const part of f.menu) { key += "/" + part; if (!by.has(key)) { const sub = []; list.push({ label: part, sub }); by.set(key, sub); } list = by.get(key); }
      list.push({ label: f.title, run: () => exportDialog(f) });
    }
    // the same order as the Mac menu: Markdown, PDF, Word, HTML, Cropped, Others (the table lists them in that order already)
    return root;
  }
  // The name a format proposes, beside the document. GitHub Markdown of a.md would be a.md itself: then the format's name is in it.
  function outName(f, source) {
    const base = source.replace(/\.[^./]+$/, ""), name = base + (f.id === "md" ? ".assembled." : ".") + f.extension;
    return name === source ? base + "." + f.id.replace(/[^A-Za-z0-9]+/g, "-") + "." + f.extension : name;
  }
  function exportDialog(f) {
    const source = buildTarget(false), d = $("#dialog"); if (!source) { toast("Nothing to export: open a document (" + DOCUMENTS + ")"); return; }
    const name = el("input", { type: "text", id: "exportName", value: outName(f, source), spellcheck: false }), cmd = el("pre", { className: "cmd" }), said = el("div", { id: "exportSays", className: "err", role: "alert" });
    const go = el("button", { className: "btn primary", id: "exportGo", textContent: "Export", onclick: () => start() }), close = el("button", { className: "btn", textContent: "Cancel", onclick: () => d.close() });
    const show = () => { cmd.textContent = `pdfmd ${source} ${f.pdfmd.join(" ")} -o ${name.value}`; go.textContent = "Export"; said.textContent = ""; go.disabled = !name.value.trim(); };
    const start = async () => {
      const replace = go.textContent === "Replace"; go.disabled = true;
      const no = await runExport(f, source, name.value.trim(), replace, () => d.close()); go.disabled = false;
      if (!no || !d.open) return;
      said.textContent = no.exists ? no.exists + " is there already." : no.message; if (no.exists) go.textContent = "Replace";
    };
    name.addEventListener("input", show); name.addEventListener("keydown", e => { if (e.key === "Enter" && !go.disabled) { e.preventDefault(); start(); } });
    d.replaceChildren(el("h2", {}, "Export as " + (f.menu[0] === "Cropped" ? "cropped " : "") + (f.menu[0] === "PDF" ? "PDF, " : "") + f.title), el("label", { htmlFor: "exportName", className: "dim" }, "File, in the project's folder"), name, said, cmd, el("div", { className: "buttons" }, close, go));
    show(); d.showModal(); name.focus(); const slash = name.value.lastIndexOf("/") + 1; name.setSelectionRange(slash, name.value.length - f.extension.length - 1);
  }
  // Runs as the server's job, as a build does. What it made is said below; the result beside the text stays what it was. It answers with the
  // reason when nothing was started, which the dialog shows, else with null.
  async function runExport(f, source, output, replace, started) {
    if (S.building) return { message: "Wait until the build has ended." };
    S.exporting = true; busy(true);
    const left = await unsaved(); if (left) { busy(false); return { message: left }; }
    const button = $("#buildBtn"), can = await api.stoppable(), lines = []; let begun = false;
    const r = await api.build({ file: source, format: f.id, output, replace, started: () => {
      begun = true; started(); S.stoppable = can; button.textContent = can ? "Stop" : "Exporting…"; $("#stBuild").textContent = "exporting " + output + "…"; $("#log").textContent = ""; buildHint(); showEmpty();
    } }, line => { lines.push(line); logLine(line); });
    busy(false); button.textContent = "Build"; buildHint(); showEmpty();
    if (!begun) return r;
    if (!r.ok) { $("#stBuild").textContent = r.stopped ? "export stopped" : "export failed"; showLog(); outcome(r, r.stopped ? "The export was stopped." : output + " was not made."); return null; }
    const made = r.outputs || [], folder = made.length > 1 ? made[0].replace(/[^/]*$/, "") : "", what = folder ? folder + " (" + made.length + " pictures)" : made[0] || output;
    $("#stBuild").textContent = "exported " + what + " in " + r.seconds.toFixed(1) + " s"; toast("Exported " + what + (r.summary ? ". " + r.summary : ""));
    S.project = await api.project().catch(() => S.project); if (S.panel === "files") renderSide();
    return null;
  }
  const logLine = line => { const log = $("#log"); $("#logEmpty").hidden = true; log.append(el("div", { className: /^OK/.test(line) ? "ok" : "" }, line)); log.scrollTop = log.scrollHeight; };
  const showLog = () => { setView("log"); if (S.layout === "editor") setLayout("split"); };
  // what went wrong and what to do come first, above pdfmd's own lines; its whole message only when they do not hold it already
  function outcome(r, words) {
    const log = $("#log"), box = el("div", { className: "outcome" }, el("b", { className: r.stopped ? "" : "err" }, words));
    if (r.summary && !r.stopped) box.append(el("span", {}, r.summary));
    if (r.place) box.append(goButton(r.place));
    if (r.message && r.message !== r.summary && !r.stopped && !log.textContent.includes(r.message.split("\n")[0])) box.append(el("div", {}, r.message));
    log.prepend(box); $("#logEmpty").hidden = true; $("#logView").scrollTop = 0;
  }
  // Saves every open file: a part that is not saved would be built as it was. The words that say what could not be saved, else "".
  async function unsaved() {
    if (anyDirty()) await saveAll();
    if (!anyDirty()) return "";
    const left = S.tabs.filter(p => { const f = S.files[p]; return f && !f.view && (p === S.cur ? S.editor.getText() : f.text) !== f.saved; });
    return left.join(", ") + " could not be saved" + (left.some(p => S.files[p].conflict || S.files[p].lost || outsideOf(p).both) ? " (changed on disk: choose a version first)" : "");
  }
  const goButton = place => el("button", { className: "btn", textContent: `Go to line ${place.line} of ${place.file}`, onclick: () => openFile(place.file, place.line).catch(e => toast(e.message)) });
  // Build makes the file that is open, a part of a longer document too. With Shift it makes the whole document: the one the part belongs to, else the
  // main file. Where the open file is no document (a bibliography, metadata) both make the main file.
  // A file that the list lacks is judged by its name: it is newer than the list, or the list of a large folder was cut short.
  // LaTeX without a \documentclass or a document environment is a chapter or a preamble of another file, which is built instead (the server's `is_document` has the same rule).
  const DOCUMENTS = "Markdown, Typst, or LaTeX with \\documentclass";
  const isDocument = path => {
    const n = S.project.tree.find(n => n.name === path), kind = n ? n.kind : (/\.(?:(md|markdown)|(typ)|(tex))$/i.exec(path || "") || []).slice(1).map((m, i) => m && ["markdown", "typst", "tex"][i]).find(Boolean);
    return kind === "markdown" || kind === "typst" || kind === "tex" && /^[^%\n]*\\(?:document(?:class|style)\b|begin\s*\{document\})/m.test(S.files[path]?.saved || "");
  };
  // Which document a part belongs to only pdfmd knows (a folder can hold two): asked when a file is opened, for the words, and again at the build.
  async function learnWhole(path) {
    const f = S.files[path]; if (!f || !isDocument(path)) return;
    f.whole = await api.document(path).catch(() => null);           // an older pdfmd has no answer: the main file then
    if (f.whole && !S.files[f.whole]) S.heads[f.whole] = asText((await api.peekFile(f.whole).catch(() => null))?.text || "");         // its header names the engine of its parts
    buildHint();
  }
  const buildTarget = whole => ((whole || !isDocument(S.cur)) && ((S.files[S.cur] || {}).whole || S.project.main)) || (isDocument(S.cur) ? S.cur : null);
  function buildHint() {
    renderHint();
    const one = buildTarget(false), all = buildTarget(true);
    $("#buildBtn").disabled = $("#buildFirst").disabled = !S.building && !one;
    $("#buildBtn").title = S.building ? "" : !one ? "Build: open a document first (" + DOCUMENTS + ")" : `Build ${one} (${keyLabel("file.build")})` + (all !== one ? `\nWith Shift: the whole document, ${all}` : "");
  }
  // THE ENGINE IN THE DOCUMENT'S HEADER (js/header.js). A part has none of its own: the document that it belongs to decides, for the part alone too.
  const headOf = target => { const home = S.files[target]?.whole || target; return home && kindOf(home) === "markdown" ? home : null; };
  const engineOf = home => (home ? AppHeader.engine(home === S.cur ? S.editor.getText() : S.files[home]?.text ?? S.heads[home] ?? "") : "");
  const engineTitle = names => names.split(",").map(n => S.exports.find(f => f.id === "pdf:" + n)?.title || n).join(", ");
  // The line is put where it can be seen and undone: in the text of the document, which comes to the front. "" takes it out.
  async function pinEngine(home, name) {
    if (S.cur !== home) await openFile(home);
    const changes = AppHeader.change(S.editor.getText(), name);
    if (changes.length) S.editor.change(changes);
    S.engine = ""; showPdf();
    toast(name ? home + " says pdf-engine: " + name + " now, for every build of it" : home + " names no engine any more");
  }
  // A build or an export runs, or has ended. A window is told (`building` in its state): it asks before it closes over one.
  function busy(on) { S.building = on; if (!on) S.exporting = S.stoppable = false; reportState(); }
  async function runBuild(whole = false) {
    if (S.building) { if (S.stoppable) { S.stoppable = false; $("#buildBtn").textContent = "Stopping…"; await api.stopBuild(); } return; }
    busy(true); if (whole) await learnWhole(S.cur);                // from here a second press is no second build
    const target = buildTarget(whole); if (!target) { busy(false); toast("Nothing to build: open a document (" + DOCUMENTS + ")"); return; }
    const left = await unsaved(); if (left) { busy(false); toast("Not built: " + left); return; }
    S.stoppable = await api.stoppable();
    const log = $("#log"), edits = S.edits; log.textContent = ""; showLog(); $("#buildBtn").textContent = S.stoppable ? "Stop" : "Building…"; $("#stBuild").textContent = "building " + target + "…"; buildHint();
    const r = await api.build({ file: target, engine: S.engine }, logLine);
    busy(false); $("#buildBtn").textContent = "Build"; buildHint(); showEmpty();
    if (!r.ok) {
      $("#stBuild").textContent = r.stopped ? "build stopped" : r.failed ? "build failed" : "no build here yet";
      outcome(r, r.stopped ? "The build was stopped." : "The PDF was not built."); return;
    }
    $("#stBuild").textContent = "built " + r.output + " in " + r.seconds.toFixed(1) + " s";
    if (!whole) hint("part-only", target);
    if (r.shown === false) return false;          // a PDF outside the project cannot be shown here
    S.notes[r.output] = { summary: r.summary, place: r.place, engine: r.instead ? r.engine : "", typed: S.edits !== edits };        // `typed`: while it was made, so the text is newer although it was saved before
    const now = await api.built(target).catch(() => null);
    finding++; takePdf({ path: r.output, of: target, made: now?.pdf === r.output ? now.made : String(Date.now()), older: S.edits !== edits }); setView("pdf");
    return true;
  }
  // The PDF of the text in front, whoever built it: the one beside the document that Build makes, or of the whole document it belongs to; of two the one made last.
  let finding = 0;
  async function findPdf() {
    const turn = ++finding, targets = [...new Set([buildTarget(false), buildTarget(true)])].filter(Boolean);
    const found = (await Promise.all(targets.map(async of => { const b = await api.built(of).catch(() => null); return b?.pdf ? { path: b.pdf, of, made: b.made, older: b.older || !!S.notes[b.pdf]?.typed } : null; }))).filter(Boolean);
    if (turn !== finding) return;               // another file is in front meanwhile, or a build has ended
    takePdf(found.reduce((a, b) => (a && a.made.padStart(24) >= b.made.padStart(24) ? a : b), null));
  }
  function takePdf(pdf) { S.pdf = pdf && { ...pdf, at: S.edits, older: pdf.older || !!(file() && !file().view && isDirty(file())) }; showPdf(); }
  // The browser loads it when it is looked at, and again only when it is another one or was made anew: it keeps its place otherwise.
  async function showPdf(again = false) {
    const frame = $("#pdfFrame"), note = $("#pdfNote"), said = S.pdf && S.notes[S.pdf.path], key = S.pdf ? S.pdf.path + "\n" + S.pdf.made : "";
    if (S.view === "pdf" && (again || key !== S.pdfShown)) {
      S.pdfShown = key;
      if (!key) frame.removeAttribute("src");
      else { const url = await api.pdfUrl(S.pdf.path); if (S.pdfShown === key) frame.src = url + "#toolbar=1&view=FitH"; }
    }
    // built, but another engine had to do it: said above the PDF, which can have the bad formula as raw code
    note.replaceChildren(); note.hidden = !said?.summary;
    if (said?.summary) { note.append(el("b", {}, said.summary)); if (said.place) note.append(goButton(said.place)); }
    const home = said?.engine && S.exports.some(f => f.id === "pdf:" + said.engine) ? headOf(S.pdf.of) : null;
    if (home && engineOf(home) !== said.engine) note.append(el("button", { className: "btn", textContent: "Always Use " + engineTitle(said.engine) + " Here", title: "Writes pdf-engine: " + said.engine + " into the header of " + home, onclick: () => pinEngine(home, said.engine).catch(e => toast(e.message)) }));
    showEmpty();
  }
  function buildMenu() {
    const engines = S.exports.filter(f => /^pdf(:|$)/.test(f.id) && !/-cropped/.test(f.id));
    const quick = [["", "Auto"], ["typst", "Typst"], ["lualatex", "LuaLaTeX"], ["xelatex", "XeLaTeX"], ["weasyprint", "WeasyPrint"]];
    const home = headOf(buildTarget(false)), own = engineOf(home), choose = (id, label) => () => { S.engine = id === own ? "" : id; toast("Build engine: " + label); };
    // the document's own engine stands in for Auto: with it in the header, Auto is that one
    if (own) { const at = quick.findIndex(q => q[0] === own), row = [own, engineTitle(own) + " (this document\u2019s)"]; if (at < 0) quick.splice(0, 1, row); else { quick[at] = row; quick.shift(); } }
    const now = S.engine || own;
    const always = !home || !now ? [] : S.engine && S.engine !== own ? [{ label: "Always Use " + engineTitle(S.engine) + " for This Document", run: () => pinEngine(home, S.engine).catch(e => toast(e.message)) }]
      : [{ label: "No Longer Always Use " + engineTitle(own) + " Here", run: () => pinEngine(home, "").catch(e => toast(e.message)) }];
    const one = buildTarget(false), all = buildTarget(true);
    const make = [one && { label: "Build " + one, keys: keyLabel("file.build"), run: () => runBuild() }, all && all !== one && { label: "Build the whole document, " + all, keys: keyLabel("file.buildWhole"), run: () => runBuild(true) }, one && isDocument(S.cur) && { label: titleOf("file.pinMain"), check: CHECKED["file.pinMain"](), run: () => pinMain() }].filter(Boolean);
    showAt($("#buildMore"), [...make, ...(make.length ? ["-"] : []), { head: "Engine" }, ...quick.map(([id, label]) => ({ label, check: now === id, run: choose(id, label) })),
      { label: "All engines (" + (engines.length - 1) + ")", sub: engines.filter(f => f.id !== "pdf").map(f => ({ label: f.menu.slice(1).concat(f.title).join(" › "), check: now === f.id.replace("pdf:", ""), run: choose(f.id.replace("pdf:", ""), f.title) })) }, ...always,
      "-", { label: titleOf("view.log"), keys: keyLabel("view.log"), run: COMMANDS["view.log"] }, ...(one ? [{ label: titleOf("file.export"), sub: exportTree() }] : [])]);
  }

  // ---------- side panels -------------------------------------------------------------------------------------------------------
  function setPanel(name) { S.panel = name; setSide(true); renderSide(); }
  // The side panel can be closed: the rail button of the open panel closes it, View, Side panel toggles it, and the choice is kept.
  function setSide(on) {
    S.sideOpen = on; document.body.dataset.side = on ? "on" : "off"; api.store.set("side", on);
    $$("#rail button[data-panel]").forEach(b => { const now = on && b.dataset.panel === S.panel; b.classList.toggle("on", now); b.setAttribute("aria-pressed", String(now)); });
    $("#sideBtn").setAttribute("aria-pressed", String(on));
    reportState();
  }
  const searchable = n => !["bib", "pdf", "image", "other"].includes(n.kind);      // the files whose text the search reads
  async function renderSide() {
    const side = $("#side"); side.textContent = ""; side.classList.toggle("headed", S.panel === "settings");
    const panel = el("div", { className: "panel" }); side.append(panel);
    if (S.panel === "files") {
      panel.append(el("h3", {}, "Files"));
      fileTree(panel);
      if (treeNote(S.project)) panel.append(el("div", { className: "dim small", style: "padding:6px 12px" }, treeNote(S.project)));
      const outline = S.cur ? await api.outline(S.cur).catch(() => []) : [];      // a file that is gone has none
      const live = S.cur ? headings(file().text) : outline;
      if (S.cur) panel.append(el("h3", {}, "Outline"));
      if (S.cur && !live.length) panel.append(el("div", { className: "row dim" }, "no headings"));
      for (const h of live) panel.append(row(h.title, "", false, () => S.editor.scrollTo(h.line), "", (h.level - 1) * 12));
    } else if (S.panel === "search") {
      const q = el("input", { type: "search", placeholder: "Search all files", value: S.searchQ }); let turn = 0; const box = el("div", { id: "hits" }); panel.append(q, box);
      const go = async () => { const mine = ++turn; S.searchQ = q.value; const texts = Object.fromEntries(S.project.tree.filter(n => searchable(n)).map(n => [n.name, (S.files[n.name] || { text: null }).text ?? null]));
        for (const n of S.project.tree) if (searchable(n) && texts[n.name] == null) texts[n.name] = (await api.readFile(n.name).catch(() => ({ text: "" }))).text;
        const hits = await api.search(q.value, texts); if (mine !== turn || !box.isConnected) return;          // a newer search, or another panel
        box.textContent = "";
        box.append(el("div", { className: "dim small", style: "padding:0 12px 6px" }, q.value ? hits.length + " matches" : ""));
        for (const h of hits.slice(0, 200)) { const d = el("div", { className: "hit" }, el("div", { className: "where" }, h.file + ":" + h.line)); d.append(h.text.slice(0, h.at), el("mark", {}, h.text.slice(h.at, h.at + h.len)), h.text.slice(h.at + h.len)); d.onclick = () => openFile(h.file, h.line); box.append(d); } };
      q.addEventListener("input", go); q.focus(); go();
    } else if (S.panel === "checks") {
      const c = await api.checks(); panel.append(el("h3", {}, "Checks"), el("div", { className: "dim small", style: "padding:0 12px 6px" }, c.note));
      for (const it of c.items) panel.append(el("div", { className: "item", onclick: () => openFile(it.file, it.line) }, el("div", { className: "t" }, el("span", { className: "lvl " + it.level }, it.level.toUpperCase()), it.file + ":" + it.line), el("div", { className: "s" }, it.message)));
    } else if (S.panel === "history") {
      const h = await api.history(); panel.append(el("h3", {}, "History"), el("div", { className: "dim small", style: "padding:0 12px 6px" }, h.note));
      const lanes = el("div", { className: "lanes" }, el("div", { className: "seg" }, ...["edits", "builds"].map(l => el("button", { className: S.historyLane === l ? "on" : "", textContent: l === "edits" ? "Edits (git)" : "Builds (.hst)", onclick: () => { S.historyLane = l; renderSide(); } }))));
      panel.append(lanes);
      if (S.historyLane === "edits") for (const e of h.edits) panel.append(el("div", { className: "item", onclick: () => diffDialog(e, h) }, el("div", { className: "t" }, e.title), el("div", { className: "s" }, `${e.id} · ${e.when.slice(0, 16).replace("T", " ")} · ${e.files.join(", ")} · +${e.plus} −${e.minus}`)));
      else for (const b of h.builds) panel.append(el("div", { className: "item", onclick: () => { setView("log"); toast("Build record " + b.id + (b.ok ? "" : ": " + b.why)); } }, el("div", { className: "t" }, el("span", { className: b.ok ? "ok" : "bad" }, b.ok ? "✓ " : "✗ "), b.title), el("div", { className: "s" }, `${b.id} · ${b.when.slice(0, 16).replace("T", " ")} · ${b.seconds} s` + (b.why ? " · " + b.why : ""))));
    } else if (S.panel === "settings") {
      settingsPanel(panel);
    }
  }
  // The files as the folders hold them: folders first, then files (as the Finder lists them); a folder opens and closes, and the choice is
  // remembered. A folder starts closed, except the ones above the file that is open.
  const ICONS = new Set(["markdown", "bib", "csv", "image", "pdf"]);
  // the server lists a project only up to its limit, and says which one (0 is a limit too)
  const treeNote = p => p.treeTruncated == null ? "" : `This folder is large: only the first ${p.treeTruncated} files and folders are listed (serve-max-files in pdfmd's setup).`;
  function fileTree(panel) {
    const root = { dirs: new Map(), files: [] };
    for (const n of S.project.tree) {
      const parts = n.name.split("/"); let d = root;
      for (const name of parts.slice(0, -1)) { if (!d.dirs.has(name)) d.dirs.set(name, { dirs: new Map(), files: [] }); d = d.dirs.get(name); }
      d.files.push(n);
    }
    const chosen = api.store.get("openDirs", {});            // folder -> true (open) or false (closed): what the author clicked
    const above = new Set(); (S.cur || "").split("/").slice(0, -1).reduce((acc, name) => { const p = acc ? acc + "/" + name : name; above.add(p); return p; }, "");
    const isOpen = p => (p in chosen ? chosen[p] : above.has(p));
    const byName = (a, b) => a.localeCompare(b, undefined, { numeric: true, sensitivity: "base" });
    const count = d => d.files.length + [...d.dirs.values()].reduce((n, s) => n + count(s), 0);
    const walk = (d, prefix, depth) => {
      for (const name of [...d.dirs.keys()].sort(byName)) {
        const path = prefix + name, sub = d.dirs.get(name), open = isOpen(path);
        const r = row(name, open ? "down" : "right", false, () => { chosen[path] = !open; api.store.set("openDirs", chosen); renderSide(); }, String(count(sub)), depth * 14);
        r.classList.add("dir"); panel.append(r);
        if (open) walk(sub, path + "/", depth + 1);
      }
      for (const n of d.files.sort((a, b) => byName(a.name, b.name))) panel.append(row(n.name.split("/").pop(), fileIcon(n), n.name === S.cur, () => window.appOpen(n.name), n.name === S.project.main ? "main" : "", depth * 14)), n.kind === "markdown" && pinButton(panel.lastChild, n.name), panel.lastChild.addEventListener("contextmenu", e => rowMenu(e, n));
    };
    walk(root, "", 0);
  }
  // At the end of a document's row: the pin of the main document, and one for another file under the pointer (its place is always kept free).
  // The menu of a file's row, by the right button. The browser's own menu (Back, Reload, Print) has nothing to say about a list of files.
  function rowMenu(e, n) {
    e.preventDefault(); e.stopPropagation();
    showMenu([{ label: "Open", run: () => window.appOpen(n.name) }, n.kind === "markdown" && { label: titleOf("file.pinMain"), check: !!S.project.mainPinned && n.name === S.project.main, run: () => pinMain(n.name) }].filter(Boolean), e.clientX, e.clientY);
  }
  function pinButton(r, path) {
    const main = path === S.project.main, on = main && !!S.project.mainPinned, b = el("button", { className: "pin" + (on ? " on" : ""), title: on ? "The main document of this folder, pinned. Click to take the pin away." : (main ? "The main document: " + (S.project.mainWhy || "") + ". Click to pin it." : "Pin as the main document"), onclick: e => { e.stopPropagation(); pinMain(path); } }, icon("pin"));
    b.setAttribute("aria-label", "Pin " + path + " as the main document"); b.setAttribute("aria-pressed", String(on)); if (main) r.classList.add("main"); r.append(b);
  }
  // The mark of a file's type (js/fileicons.js), else the icon of its kind.
  function fileIcon(n) {
    const mark = AppFileIcons.icon(S.fileIcons, n.name, setting("fileIcons")); if (!mark) return icon(ICONS.has(n.kind) ? n.kind : "file");
    const i = el("i", { className: "i" + (mark.colour ? " tinted" : "") }); i.style.setProperty("--i", mark.mask); if (mark.colour) i.style.setProperty("--tint", `var(--${mark.colour})`); return i;
  }
  function row(label, name, on, run, meta = "", indent = 0) { const r = el("div", { className: "row" + (on ? " on" : ""), style: "padding-left:" + (12 + indent) + "px" }, name ? (typeof name === "string" ? icon(name) : name) : "", el("span", { className: "name" }, label), meta ? el("span", { className: "meta" }, meta) : ""); r.onclick = run; return r; }
  const headings = AppOutline.headings;
  // ---------- the settings (their words and groups: js/settings.js) ----------
  // A search over all pages, the pages, and one of them: its groups, its numbers behind Advanced, the way back to the defaults.
  function settingsPanel(panel) {
    const rows = S.schema.filter(s => s.platforms.includes(PLATFORM) && !(s.tab === "Colours" && window.__colophonColours)), keys = !window.__colophonKeys;          // the Mac's Settings window has the colours and the shortcuts
    const tabs = [...new Set(rows.map(s => s.tab)), ...(keys ? ["Shortcuts"] : [])]; if (!tabs.includes(S.sideTab)) S.sideTab = tabs[0];
    const find = el("input", { type: "search", id: "settingFind", placeholder: "Search settings", value: S.settingFind || "", autocomplete: "off" }), bar = el("div", { className: "stabs" }), body = el("div", { id: "settingRows" });
    find.setAttribute("aria-label", "Search settings");
    const draw = () => {
      const query = find.value.trim(); S.settingFind = find.value; body.textContent = "";
      bar.replaceChildren(...tabs.map(t => el("button", { className: !query && t === S.sideTab ? "on" : "", textContent: t, onclick: () => { S.sideTab = t; find.value = ""; draw(); body.scrollTop = 0; } })));
      if (query) {
        for (const t of tabs) {
          const hits = rows.filter(s => s.tab === t && AppSettings.found(s, query)), part = el("div");
          part.append(el("h3", {}, t), ...hits.map(s => (/^color\./.test(s.key) ? colourRow(s) : settingRow(s)))); const n = t === "Shortcuts" ? shortcutRows(part, query) : hits.length;
          if (n) body.append(part);
        }
        if (!body.firstChild) body.append(el("div", { className: "dim none" }, "No setting for “" + query + "”"));
        return;
      }
      if (S.sideTab === "Shortcuts") { shortcutRows(body); if (Object.keys(S.own).length) body.append(restore(() => { api.store.set("shortcuts", undefined); useKeys({}); tips(); buildHint(); })); return; }
      const page = AppSettings.page(rows, S.sideTab);
      for (const g of page.groups) body.append(g.title ? el("h3", {}, g.title) : "", ...g.rows.map(settingRow));
      if (page.colours.length) body.append(el("h3", { className: "wells" }, "Colours", el("span", {}, "Light"), el("span", {}, "Dark"), el("span")), ...page.colours.map(colourRow));
      if (page.rare.length) {
        const more = el("details", { className: "more", open: S.settingMore === S.sideTab, ontoggle: () => { S.settingMore = more.open ? S.sideTab : S.settingMore === S.sideTab ? "" : S.settingMore; } }, el("summary", {}, "Advanced"));
        const kinds = page.rare.filter(s => /^category\./.test(s.key)); more.append(...page.rare.filter(s => !kinds.includes(s)).map(settingRow));
        if (kinds.length) more.append(el("h3", {}, "Coloured as the theme's"), ...kinds.map(settingRow)); body.append(more);
      }
      if (S.sideTab === "Editor" && S.hintsSeen) body.append(el("div", { className: "field" }, el("button", { className: "btn", id: "hintsAgain", textContent: "Show the First-Time Explanations Again", disabled: !S.hintsSeen.length,
        onclick: () => { S.hintsSeen = []; api.seeHint(null).catch(() => {}); renderSide(); toast("Each one is shown again when it next matters"); } })));
      const own = rows.filter(s => s.tab === S.sideTab && setting(s.key) !== s.default);
      if (own.length) body.append(restore(() => { for (const s of rows) if (s.tab === S.sideTab) api.clearSetting(s.key); for (const s of own) { S.settings[s.key] = s.default; applySetting(s.key); } }));          // also a value that only happens to be the default
    };
    const restore = run => el("div", { className: "field" }, el("button", { className: "btn", textContent: "Restore Defaults", title: "Everything on this page goes back to what Colophon came with", onclick: () => { run(); renderSide(); } }));
    find.oninput = draw; panel.append(find, bar, body); draw();
  }
  function settingRow(s) {
    const cur = setting(s.key), id = "set-" + s.key.replace(".", "-"), says = AppSettings.sentence(s), err = el("div", { className: "err", role: "alert" }); let input;
    const commit = async () => { const r = await api.setSetting(s.key, input.type === "checkbox" ? (input.checked ? "1" : "0") : input.value.replace(/\s+/g, " "));
      if (r.error) { err.textContent = r.error; } else { err.textContent = ""; S.settings[s.key] = r.value; if (input.type !== "checkbox") input.value = r.value; applySetting(s.key); } };
    if (s.kind === "flag") input = el("input", { type: "checkbox", checked: cur === "1" });
    else if (s.kind === "choice") input = el("select", {}, ...(s.choices || []).map(c => el("option", { value: c, textContent: AppSettings.nameOf(s, c), selected: c === cur })));
    else if (s.kind === "number") input = el("input", { type: "text", value: cur, className: "number" });
    else { input = el("textarea", { value: cur, rows: cur.length > 28 ? 2 : 1, spellcheck: false, onkeydown: e => { if (e.key === "Enter") { e.preventDefault(); commit(); } } }); }          // one line of text, shown whole: a list of colours is longer than the panel is wide
    input.id = id; input.onchange = commit; const label = el("label", { title: s.key }, AppSettings.label(s)); label.htmlFor = id;
    const help = says ? el("div", { className: "help", id: id + "-help" }, says) : ""; if (help) input.setAttribute("aria-describedby", help.id);
    const row = el("div", { className: "field" + (s.kind === "flag" || s.kind === "number" ? " short" : "") }, label, input, help, err); row.dataset.key = s.key; return row;
  }
  // One role of the colouring: its colour while the window's system is light and while it is dark, and the way back to the theme's.
  function colourRow(s) {
    const role = s.key.slice(6), row = el("div", { className: "field wells" }, el("label", { title: s.key }, AppSettings.label(s))), now = dark => { if (S.fileIcons.colours[role]) return AppFileIcons.colours(S.fileIcons, role, setting)[+dark]; const c = AppColours.resolve(S.syntaxes, api.themes, setting, dark); return (role === "lineNumbers" ? c.numbers : c.roles[role]) || c.text || (dark ? "#e6e6e8" : "#1d1d1f"); };
    const wells = [false, true].map(dark => { const w = el("input", { type: "color", value: now(dark), title: dark ? "Dark" : "Light" }); w.setAttribute("aria-label", AppSettings.label(s) + (dark ? ", dark" : ", light")); return w; });
    const back = el("button", { className: "link", textContent: "Reset", title: "Back to the theme's colour", onclick: () => { api.clearSetting(s.key); S.settings[s.key] = ""; applySetting(s.key); wells.forEach((w, i) => { w.value = now(!!i); }); back.style.visibility = "hidden"; } });
    const own = () => { back.style.visibility = setting(s.key) ? "" : "hidden"; };         // its place is kept
    for (const w of wells) w.onchange = async () => { const r = await api.setSetting(s.key, wells.map(x => x.value).join(",")); if (r.value) { S.settings[s.key] = r.value; applySetting(s.key); own(); } };
    row.append(...wells, back); row.dataset.key = s.key; own(); return row;
  }
  // A row for each command of the page: a click on its key waits for a new one (Esc leaves it, Delete takes it away).
  function shortcutRows(panel, query = "") {
    let menu = "", shown = 0; const err = el("div", { className: "err", role: "alert" });
    for (const id of keyIds().filter(ownKey)) {
      const home = S.commands.menus.find(m => m.items.includes(id)).title;
      if (query && !query.toLowerCase().split(/\s+/).every(w => (home + " " + titleOf(id) + " shortcut").toLowerCase().includes(w))) continue;
      shown++; if (home !== menu && !query) panel.append(el("h3", {}, menu = home));
      const key = el("button", { className: "key", textContent: AppKeys.label(keyOf(id), MAC) || "–", title: "Click, then press the new shortcut. Esc leaves it as it is, Delete takes it away." });
      key.dataset.id = id; key.setAttribute("aria-label", "Shortcut of " + titleOf(id) + ": " + key.textContent);
      const line = el("div", { className: "shortcut" }, el("span", {}, titleOf(id)), key);
      if (id in S.own) line.append(el("button", { className: "link", textContent: "Default", onclick: () => choose(id, undefined, line) }));
      if (browserKeeps(keyOf(id))) line.append(el("div", { className: "help" }, "The browser keeps this key for itself."));
      key.onclick = () => { key.focus(); key.textContent = "Press the keys"; key.classList.add("waits"); S.waiting = e => {
        const pressed = AppKeys.pressed(e), bare = !(e.ctrlKey || e.altKey || e.shiftKey || e.metaKey);
        if (e.type === "keydown" && !pressed && !/^(Escape|Delete|Backspace)$/.test(e.key)) return;              // only Ctrl so far
        S.waiting = null; key.classList.remove("waits"); key.textContent = AppKeys.label(keyOf(id), MAC) || "–";
        if (e.type === "keydown" && !(bare && e.key === "Escape")) choose(id, bare && /^(Delete|Backspace)$/.test(e.key) ? "none" : AppKeys.label(pressed, MAC), line);
      }; };
      key.onblur = e => S.waiting && S.waiting(e);
      panel.append(line);
    }
    return shown;
    function choose(id, text, line) {
      const own = { ...S.own }; if (text === undefined || (text !== "none" && AppKeys.parse(text) === AppKeys.keyOf(S.commands.commands[id], MAC))) delete own[id]; else own[id] = text;
      const now = force(own).refused, bad = Object.keys(now).find(i => i === id || !(i in S.force.refused));         // another own choice is not pushed out either
      if (bad) {
        const other = bad === id ? now[bad] : bad, shown = AppKeys.label(AppKeys.parse(own[bad]), MAC) || text;
        err.textContent = now[bad] === "" ? shown + " would be typed into the text: use it with " + (MAC ? "⌃, ⌥ or ⌘." : "Ctrl or Alt.") : shown + " is already the shortcut of “" + titleOf(other) + "”.";
        line.after(err); return;
      }
      api.store.set("shortcuts", Object.keys(own).length ? own : undefined); useKeys(own); tips(); buildHint();
      const side = $("#side"), at = $("#settingRows").scrollTop;            // the list is drawn anew, at the same place
      renderSide().then(() => { $("#settingRows").scrollTop = at; const b = $$(".shortcut .key", side).find(k => k.dataset.id === id); if (b) b.focus({ preventScroll: true }); });
    }
  }
  function markLook() {
    const css = document.documentElement.style;
    css.setProperty("--mark-ground", Math.min(100, Math.max(0, num("outsideMarkOpacity"))) + "%"); css.setProperty("--card-lines", Math.max(1, num("outsideCardLines")));
  }
  function applySetting(key) {
    if (/^(theme|color\.|category\.)/.test(key)) colourText();
    if (key === "editorKind") switchEditorKind(setting("editorKind"));
    if (key === "diskCheckMs") scheduleDiskCheck();
    if (key === "tabWidth" || key === "tabSpaces" || key === "wrapIndent") setIndent();
    if (key === "fontSize") sizeText();
    if (/^(mark(Brackets|SameWords)|pairMarkOpacity|bracketScanChars)$/.test(key)) setPairs();
    if (key === "textInset" || key === "lineNumberSeparator") spaceText();
    if (key === "autosaveDelayMs") saveSoon();
    if (key === "scrollTogether") { S.together?.followText(); reportState(); }
    if (key === "tabNameMin") renderTabs();
    if (key === "fileIcons" && S.panel === "files") renderSide();
    if (key === "mainDocument") api.project().then(p => { S.project = p; showMain(); }, () => {});
    if (key === "outsideMarkOpacity" || key === "outsideCardLines") markLook();
    if (key === "renderMode") { banner(""); if (setting(key) !== "manual") renderLive(); }
    if (key === "focusLeaveButton") document.body.dataset.focusButton = flag("focusLeaveButton") ? "on" : "off";
    if (key === "renderAutoMaxLines" || key === "renderDelayMs") toast(key + " = " + setting(key));
  }
  function diffDialog(e, h) {
    const d = $("#dialog"); d.textContent = ""; const diff = h.diff[e.id];
    d.append(el("h2", {}, e.title), el("div", { className: "dim small", style: "margin-bottom:8px" }, `${e.id} · ${e.files.join(", ")} · +${e.plus} −${e.minus}`));
    if (diff) { const pre = el("pre", { className: "diff" }); diff.split("\n").forEach(l => pre.append(el("div", { className: l[0] === "+" ? "a" : l[0] === "-" ? "d" : l[0] === "@" ? "h" : "" }, l || " "))); d.append(pre); }
    else d.append(el("div", { className: "dim" }, "This sample has no diff stored for this edit. The real one is `git diff` of the folder, drawn here."));
    d.append(el("div", { className: "buttons" }, el("button", { className: "btn", disabled: true, title: "needs the core (git restore)", textContent: "Restore this version" }), el("button", { className: "btn primary", textContent: "Close", onclick: () => d.close() })));
    d.showModal();
  }

  // ---------- chrome: menus, layouts, views, splitters ---------------------------------------------------------------------------
  function setLayout(l) {
    if (l === "tab" && window.NATIVE) return;
    if (l === "tab") { window.open(location.pathname + "#preview", "app-preview"); toast("Preview opened in a browser tab; it follows this page"); return; }
    if (l === "focus" && S.layout !== "focus" && flag("focusHint")) toast("Focus mode: press Esc to leave it", 4500);
    S.layout = l; document.body.dataset.layout = l; $("#resultBtn").setAttribute("aria-pressed", String(resultShown())); api.store.set("layout", l); reportState(); S.together?.followText();
  }
  const resultShown = () => S.layout === "split" || S.layout === "preview";
  const stacked = () => S.layout === "split" && matchMedia("(max-width: 700px)").matches;       // a narrow window: the result stands under the text (app.css)
  // What a view says while it has nothing to show, and whether the PDF is older than the text.
  const pdfIsOld = () => !!S.pdf && (S.pdf.older || S.pdf.at !== S.edits);
  function showAge() { $("#pdfAge").hidden = S.view !== "pdf" || !pdfIsOld(); }
  function showEmpty() {
    const none = !S.pdf; $("#pdfFrame").hidden = none; $("#pdfEmpty").hidden = !none;
    $("#pdfEmpty span").textContent = S.building && !S.exporting ? "The PDF is being made…" : "No PDF yet."; $("#buildFirst").hidden = S.building;
    $("#logEmpty").hidden = !!$("#log").textContent; $("#logEmpty").textContent = S.exporting ? "The file is being made…" : S.building ? "The PDF is being made…" : "Nothing has been built yet."; showAge();
  }
  function setView(v) { S.view = v; document.body.classList.toggle("first-view", v === "html"); $("#viewSeg [data-view=log]").hidden = v !== "log" && !$("#log").textContent; showEmpty(); $$("#viewSeg button").forEach(b => b.classList.toggle("on", b.dataset.view === v)); $("#liveView").hidden = v !== "html"; $("#pdfView").hidden = v !== "pdf"; $("#logView").hidden = v !== "log"; showPdf(); S.together?.followText(); }
  // A menu of commands.json, with the commands that this page has and can do where it runs. What the Mac keeps in the Colophon menu stands at the end
  // of another one here (`noAppMenu`).
  function menuItems(id) {
    const moved = Object.keys(S.commands.noAppMenu).filter(c => S.commands.noAppMenu[c] === id), menu = S.commands.menus.find(m => m.id === id);
    const items = [...menu.items, "-", ...moved].filter(c => c === "-" || ((c in COMMANDS || c === "file.export") && !(ABSENT[c] && ABSENT[c]())));
    return items.filter((c, i) => c !== "-" || (i > 0 && items[i - 1] !== "-" && items.slice(i).some(o => o !== "-"))).map(c => (c === "-" ? c
      : c === "file.export" ? { label: titleOf(c), sub: exportTree() }
      : { label: titleOf(c), keys: c === "file.openFolder" ? window.__colophonHost.openFolderLabel : keyLabel(c), check: !!(CHECKED[c] && CHECKED[c]()), run: COMMANDS[c] }));
  }
  // Asks for a line of the open file: its number, `line:column`, or `-1` for the last one.
  function goToLine() {
    if (!file() || file().view) return;
    const d = $("#dialog"), ed = S.editor, input = el("input", { type: "text", id: "goLine", autocomplete: "off", value: ed.selection().line });
    input.setAttribute("aria-label", "Line");
    const form = el("form", { onsubmit: e => {
      e.preventDefault(); const place = AppPlaces.read(input.value, ed.lineCount());
      if (!place) { input.setAttribute("aria-invalid", "true"); input.select(); return; }
      d.close(); ed.scrollTo(place.line, place.column); ed.focus();
    } }, el("h2", {}, "Go to Line"), input, el("span", { className: "dim" }, " 1 to " + ed.lineCount()),
      el("div", { className: "buttons" }, el("button", { type: "button", className: "btn", textContent: "Cancel", onclick: () => d.close() }), el("button", { className: "btn primary", textContent: "Go" })));
    d.textContent = ""; d.append(form); d.showModal(); input.select();
  }
  function about() {
    const d = $("#dialog"); d.textContent = "";
    d.append(el("h2", {}, "Colophon " + $("meta[name=colophon-version]").content), el("div", {}, "Your files, the text and the PDF side by side. What it builds, pdfmd builds."),
      el("div", { className: "dim" }, "An early alpha."),
      el("div", { className: "buttons" }, el("button", { className: "btn primary", textContent: "Close", onclick: () => d.close() })));
    d.showModal();
  }
  function drag(splitter, onMove) {
    splitter.addEventListener("pointerdown", e => { splitter.setPointerCapture(e.pointerId); splitter.classList.add("drag"); const move = ev => onMove(ev); const up = () => { splitter.classList.remove("drag"); splitter.removeEventListener("pointermove", move); splitter.removeEventListener("pointerup", up); }; splitter.addEventListener("pointermove", move); splitter.addEventListener("pointerup", up); });
  }

  function refreshAll() { const f = file(); buildHint(); document.body.dataset.file = S.cur ? "on" : "off"; showProjectStart(); document.title = S.project.name + " \u2013 Colophon"; $("#stKind").textContent = S.cur ? (S.cur.endsWith(".md") ? "Markdown" : S.cur.endsWith(".bib") ? "BibTeX" : f?.view === "pdf" ? "PDF" : "text") : ""; if (f) { if (f.view) { clearTimeout(S.countTimer); clearTimeout(S.selectTimer); showCounts(); } else countText(); renderLive(); } }

  // ---------- the native window (WKWebView): it owns the shortcuts and the menu bar and calls these; the page tells it what to show -----------
  // Everything the page does, by its name in commands.json.
  const COMMANDS = {
    "app.about": about, "app.settings": () => setPanel("settings"),
    "file.openFolder": () => window.NATIVE.post({ type: "command", command: "openFolder" }), "file.newTab": () => newFile().catch(e => toast(e.message)),
    "file.closeTab": () => (S.tabs.length < 2 && ownWindow() ? COMMANDS["file.closeWindow"]() : S.cur && closeTab(S.cur)),      // the last tab takes the window with it, which asks as it does by its red button
    "file.closeWindow": () => window.NATIVE.post({ type: "command", command: "closeWindow" }), "file.save": save, "file.build": () => runBuild(), "file.buildWhole": () => runBuild(true), "file.pinMain": () => pinMain(), "file.print": () => printPdf().catch(e => toast(e.message, 4500)),
    "edit.undo": () => (pdfHere() || S.editor).undo(), "edit.redo": () => S.editor.redo(), "edit.goToLine": () => (pdfHere() ? pdfHere().askPage() : goToLine()), "edit.findAll": () => setPanel("search"),
    "edit.find": () => (pdfHere() ? pdfHere().find() : S.find.open()), "edit.replace": () => (pdfHere() ? pdfHere().find() : S.find.open(true)), "edit.findNext": () => (pdfHere() ? pdfHere().next(1) : S.find.go(1)), "edit.findPrevious": () => (pdfHere() ? pdfHere().next(-1) : S.find.go(-1)),
    "edit.findSelection": () => (pdfHere() ? pdfHere().find(String(getSelection())) : S.find.useSelection()),
    "edit.nextChange": () => withOutside(o => o.next()), "edit.keepChanges": () => withOutside(o => o.keepAll()), "edit.putBackChanges": () => withOutside(o => o.putAllBack()),
    "view.split": () => setLayout("split"), "view.editorOnly": () => setLayout("editor"), "view.previewOnly": () => setLayout("preview"),
    "view.preview": () => setLayout(resultShown() ? "editor" : "split"), "view.log": () => { if (!resultShown()) setLayout("split"); setView("log"); },
    "edit.symbol": () => symbolsPicker([$("#insertBtn"), $("#menus [data-menu=insert]"), $("#menuBtn")].find(b => b.offsetParent) || $("#topbar")),
    "view.previewTab": () => setLayout("tab"), "view.focus": () => setLayout("focus"), "view.scrollTogether": () => { const on = flag("scrollTogether") ? "0" : "1"; S.settings.scrollTogether = on; api.setSetting("scrollTogether", on); applySetting("scrollTogether"); },
    "view.zoomIn": () => (pdfHere() ? pdfHere().zoom(1) : sizeText(S.larger + num("fontSizeStep"))), "view.zoomOut": () => (pdfHere() ? pdfHere().zoom(-1) : sizeText(S.larger - num("fontSizeStep"))), "view.actualSize": () => (pdfHere() ? pdfHere().zoom(0) : sizeText(0)),
    "view.sidePanel": () => setSide(!S.sideOpen), "view.files": () => setPanel("files"),
    "view.reload": reload, "view.codeMirror": () => switchEditorKind("codemirror"), "view.plainBox": () => switchEditorKind("plain"),
    "window.nextTab": () => cycleTab(1), "window.previousTab": () => cycleTab(-1),
  };
  // Insert and Format: every command of the table that puts something into the text.
  const puts = id => { const c = S.commands.commands[id]; return !!c && (c.text || c.lines || c.shift || c.heading) !== undefined; };
  const zooms = id => /^view\.(zoomIn|zoomOut|actualSize)$/.test(id);
  function takeCommands(table) { S.commands = table; for (const id in table.commands) if (puts(id)) COMMANDS[id] = () => { const by = table.commands[id].shift; if (by && pdfHere()) pdfHere().travel(by); else if (S.cur && !file().view) (S.asks[id] || insert)(id); }; }
  // which rows carry a tick, and which are not there where the page runs
  const layoutIs = l => () => S.layout === l, panelIs = p => () => !!S.sideOpen && S.panel === p;
  const CHECKED = {
    "view.split": layoutIs("split"), "view.editorOnly": layoutIs("editor"), "view.previewOnly": layoutIs("preview"), "view.focus": layoutIs("focus"),
    "file.pinMain": () => !!S.project.mainPinned && S.cur === S.project.main, "view.sidePanel": () => S.sideOpen, "view.preview": resultShown, "view.files": panelIs("files"),
    "view.scrollTogether": () => flag("scrollTogether"), "view.codeMirror": () => S.editor.kind === "codemirror", "view.plainBox": () => S.editor.kind === "textarea",
  };
  const ownWindow = () => !!window.NATIVE && (!window.__colophonHost || !!window.__colophonHost.closeWindow);       // a window that closes when the page asks for it: the Mac's, and a shell that says so
  const ABSENT = { "file.closeWindow": () => !ownWindow(), "file.openFolder": () => !(window.NATIVE && window.__colophonHost && window.__colophonHost.openFolder), "view.previewTab": () => !!window.NATIVE };
  // What a native window asks for by an older name, or has no row in a menu.
  const NAMES = { save: "file.save", render: "view.reload", reload: "view.reload", build: "file.build", buildWhole: "file.buildWhole", newTab: "file.newTab", closeTab: "file.closeTab",
    undo: "edit.undo", redo: "edit.redo", settings: "app.settings", layoutSplit: "view.split", layoutEditor: "view.editorOnly", layoutPreview: "view.previewOnly",
    layoutFocus: "view.focus", nextTab: "window.nextTab", previousTab: "window.previousTab", toggleSide: "view.sidePanel" };
  // key -> command. Undo and Redo are the editor's own keys, the folder's key is the Windows shell's (a setting of it), and the Mac's window has its own
  // Settings and About.
  const ownKey = id => !(/^(edit\.(undo|redo)|file\.openFolder)$/.test(id) || (/^app\./.test(id) && window.NATIVE && !window.__colophonHost) || (ABSENT[id] && ABSENT[id]()));
  const pageKeys = () => new Map(Object.keys(COMMANDS).filter(id => keyOf(id) && ownKey(id)).map(id => [keyOf(id), id]));
  // The number keys of the Windows window (`winNumbers` in the table): 1 to 8 is that tab, 9 the last one.
  const tabOf = key => {
    const n = window.__colophonHost && /[1-9]$/.test(key) && key.slice(-1);
    return n && AppKeys.parse(S.commands.commands["window.tabs"].winNumbers + "+" + n) === key ? (n === "9" ? "tabLast" : "tab" + n) : undefined;
  };
  function onKey(e) {
    if (document.body.inert) return;
    if (S.waiting) { e.preventDefault(); e.stopPropagation(); S.waiting(e); return; }          // a new shortcut is being pressed (settings)
    if (pops.length && menuKey(e)) { e.preventDefault(); e.stopPropagation(); return; }
    if (e.key === "Escape" && S.layout === "focus") setLayout("split");
    const key = AppKeys.pressed(e), id = S.keys.get(key) || tabOf(key) || (/[=+]$/.test(key) && S.keys.get(key.replace("shift+", "").replace(/\+$/, "=")));      // the + of Zoom In is the = key with Shift, or a key of its own
    if (!id && pdfHere() && key === keyOf("edit.undo") && !e.target.closest?.("input, textarea")) { e.preventDefault(); e.stopPropagation(); COMMANDS["edit.undo"](); return; }      // no editor has it here
    if (!id || ((puts(id) || zooms(id)) && !(e.target.closest && (e.target.closest("#editor") || ((zooms(id) || S.commands.commands[id].shift) && pdfHere() && !e.target.closest("input, textarea")))))) return;      // a template goes into the text, not into a search field; outside of the text the zoom is the browser's
    e.preventDefault(); e.stopPropagation();                                                 // before the editor's own binding (Mod-i selects the parent syntax)
    if (!e.repeat || zooms(id)) COMMANDS[id]();                                                         // a key that is held down is pressed once (a second Build would be Stop)
  }
  // A question with its answers as buttons ([word, label], the first is the usual one); "" when it is closed without one.
  const ask = (title, text, answers) => new Promise(done => {
    const d = $("#dialog"); let said = ""; d.textContent = "";
    d.append(el("h2", {}, title), el("div", { className: "dim" }, text), el("div", { className: "buttons" }, el("button", { className: "btn", textContent: "Cancel", onclick: () => d.close() }),
      ...answers.map(([word, label], i) => el("button", { className: i ? "btn" : "btn primary", textContent: label, onclick: () => { said = word; d.close(); } })).reverse()));
    const closed = () => { if (d.open) return; d.removeEventListener("close", closed); done(said); };       // while it is open: the event of the dialog before it, which comes late
    d.addEventListener("close", closed); d.showModal(); d.querySelector(".primary").focus();
  });
  // Print PDF: the one in front, with its marks, else the one of the text; it is built first where there is none, or a newer text and the person wants that.
  // A browser prints a PDF in a frame; the Mac's web view cannot, its window does.
  async function printPdf() {
    const here = pdfHere(); let path = file()?.view === "pdf" ? S.cur : null;
    if (!path) {
      await findPdf(); const target = S.pdf?.of || buildTarget(false);
      if (!target) { toast("Nothing to print: open a document (" + DOCUMENTS + ")", 4000); return; }
      const answer = !S.pdf ? await ask("Print " + target, "There is no PDF of it yet.", [["build", "Build and Print"]])
        : pdfIsOld() ? await ask("Print " + S.pdf.path, "The text is newer than this PDF.", [["build", "Build and Print"], ["as-is", "Print as It Is"]]) : "as-is";
      if (answer === "build" && S.building) { toast("A build is running: print when it is done", 4000); return; }
      if (!answer || (answer === "build" && !await runBuild(target !== buildTarget(false)))) return;
      path = S.pdf.path;
    }
    if (here?.dirty() && !(await here.save())) { toast("Not printed: the marks in " + path + " are not saved yet", 4500); return; }
    if (window.NATIVE && !window.__colophonHost) { window.NATIVE.post({ type: "print", path }); return; }
    const url = await api.rawUrl(path); if (!url) { toast("The demo has no PDF to print"); return; }
    $("#printFrame")?.remove();
    const frame = el("iframe", { id: "printFrame", title: "Printing", src: url + "&v=" + Date.now(), tabIndex: -1 }); frame.setAttribute("aria-hidden", "true");
    frame.onload = () => { try { frame.contentWindow.focus(); frame.contentWindow.print(); } catch { window.open(url, "_blank", "noopener"); } };      // a browser whose viewer may not be told to print: a tab of its own
    document.body.append(frame);
  }
  // Reload: what is on disk is read again (a file with changes that are not saved asks which to keep) and the result beside the text is made anew.
  async function reload() {
    if (await api.live()) await checkDisk();
    await findPdf(); if (S.view === "pdf" && S.pdf) await showPdf(true);       // another program may have built it
    await renderLive(false, true);
  }
  function cycleTab(d) { if (S.tabs.length > 1) openFile(S.tabs[(S.tabs.indexOf(S.cur) + d + S.tabs.length) % S.tabs.length]); }
  // command-1 .. command-8 of the native window: the nth tab; a number past the last tab does nothing
  for (let n = 1; n <= 8; n++) COMMANDS["tab" + n] = () => { const p = S.tabs[n - 1]; if (p) openFile(p); };
  COMMANDS.tabLast = () => { const p = S.tabs[S.tabs.length - 1]; if (p) openFile(p); };   // command-9: the last tab, whatever their number
  // The native window opens a file of the project in a tab (the file it was editing); false when there is no such file.
  window.appOpen = async path => { try { await openFile(path); return true; } catch (e) { toast("Could not open " + path + ": " + (e.message || e)); return false; } };
  // A window that draws the tabs itself: the cross of a tab (true = it is closed), and a tab dragged to another place, counted from 0 among the others.
  window.appCloseTab = async path => { if (!S.tabs.includes(path)) return false; await closeTab(path); return !S.tabs.includes(path); };
  window.appMoveTab = (path, index) => {
    if (!S.tabs.includes(path)) return false;
    const others = S.tabs.filter(p => p !== path);
    others.splice(Math.max(0, Math.min(Math.trunc(index) || 0, others.length)), 0, path);
    S.tabs = others; renderTabs(); return true;
  };
  // The native window hands over the text of an unsaved new file: a new tab of the project that holds it (unsaved, so the dot shows).
  window.appAdopt = async text => { try { if (!(S.project.unsaved && file() && !file().view && !S.editor.getText())) await newFile(); S.editor.replaceSelection(text, false); return true; } catch (e) { toast("Could not take the text over: " + (e.message || e)); return false; } };
  // The native window saves the current file before it leaves for the plain editor: {saved: the file has nothing unsaved now, dirty: some tab has}.
  window.appSave = async () => { await save(); const f = file(); return { saved: !f || S.editor.getText() === f.saved, dirty: anyDirty() }; };
  // The native window before the app quits: whether anything is unsaved now (the state it was told may be a key press late), and saving
  // every tab that has changes ({dirty: some tab still has them}: a save was refused, the window then keeps the app from quitting).
  // Lines that wait for a choice count as unsaved: the other program's version of them would go with the window. So does the text of a file that is gone.
  window.appDirty = () => homeless() || anyDirty() || S.tabs.some(p => S.files[p]?.lost || outsideOf(p).both || unsavedMarks(p));
  const saveMarks = () => Promise.all(S.tabs.filter(unsavedMarks).map(p => S.files[p].pdf.save()));
  // The native windows call this before they close or quit: what the pause in the typing would save is saved now. true = something is left that only the person can settle.
  window.appSettle = async () => {
    while (S.tabs.some(p => S.files[p]?.saving)) await new Promise(r => setTimeout(r, 20));
    await Promise.all([autosave(), num("autosaveDelayMs") > 0 ? saveMarks() : null]);
    return window.appDirty();
  };
  window.addEventListener("beforeunload", e => { if (!window.NATIVE && S.project && window.appDirty()) e.preventDefault(); });      // the native windows ask by themselves
  // A replacement server has another origin. Transfer open buffers and the exact versions they
  // were opened against, so an external edit during the restart still produces a conflict.
  window.appCheckpoint = () => {
    if (file() && !file().view) {
      file().text = S.editor.getText();
      file().sel = S.editor.selection().from;
    }
    document.body.inert = true;
    return { cur: S.cur, tabs: S.tabs.map(p => [p, S.files[p], api.fileVersion(p), S.editor.outside?.marks(p) || []]) };
  };
  window.appResume = () => { document.body.inert = false; };
  window.appRestoreTabs = async checkpoint => {
    if (checkpoint) {
      S.tabs.forEach(p => S.editor.forgetDocument(p));
      S.tabs = [];
      S.cur = null;
      S.files = Object.create(null);
      for (const [p, f, version, marks] of checkpoint.tabs) {
        S.tabs.push(p);
        S.files[p] = opened({ ...f, saving: false, closing: false });
        api.restoreFileVersion(p, version);
        if (marks?.length && S.editor.outside) S.editor.outside.take(p, [], marks, f.text);      // the other program's lines are nowhere but here
      }
      if (checkpoint.cur) await openFile(checkpoint.cur);
      else { await showViewer(null); S.editor.setText("", null); renderTabs(); refreshAll(); }
      saveSoon();                                   // what the old server could not take any more
    }
    return nativeState();
  };
  // The folder of a saved text takes over from the one it waited in: `names` says what each file is called there. The texts are read from the disk, where a link may
  // have changed with the name of its picture; what was not taken along (a PDF that a build made) loses its tab.
  window.appMoved = async (checkpoint, names) => {
    const tabs = [];
    for (const [old, was] of checkpoint.tabs) {
      const path = names[old]; if (!path) continue;
      if (was.view) { tabs.push([path, { view: was.view, text: "", saved: "", sel: 0, original: "" }, null, []]); continue; }
      const text = asText((await api.readFile(path)).text);
      tabs.push([path, { text, saved: text, original: text, sel: Math.min(was.sel || 0, text.length) }, api.fileVersion(path), []]);
    }
    S.project = await api.project();
    const cur = names[checkpoint.cur] || (tabs[0] || [])[0];
    if (cur) toast("Saved " + cur);
    return window.appRestoreTabs({ cur, tabs });
  };
  async function saveAll() {
    for (const p of [...S.tabs]) {
      const f = S.files[p]; if (!f || f.view) continue;
      const text = p === S.cur ? (f.text = S.editor.getText()) : f.text;
      if (text === f.saved) continue;
      await writeTab(p, f, text);
    }
    renderTabs();
  }
  window.appSaveForBuild = async () => { await saveAll(); return anyDirty(); };       // a build takes the texts as they stand, also where lines wait for a choice
  window.appSaveAll = async () => {
    await saveAll(); await saveMarks();
    const waiting = S.tabs.find(p => S.files[p]?.lost || outsideOf(p).both), lost = S.files[waiting]?.lost;
    if (waiting) { if (waiting !== S.cur) await openFile(waiting); toast(lost ? waiting + LOST[lost] + "." + ONLY_HERE : "Choose between your lines and the other program's in " + waiting + " first", 4500); }
    return { dirty: window.appDirty() };
  };
  // ---------- a file that another program changed: js/merge.js says what becomes of it, the editor marks it ----------------------
  const outsideOf = path => S.editor.outside?.count(path) || { taken: 0, both: 0 };
  // The places that wait for a choice, each told by its two versions; and whether one waits that is not among `seen`: nobody knows of it yet.
  const waitingIn = path => S.editor.outside?.waiting(path) || [];
  function unseen(path, seen) { const left = [...seen]; return waitingIn(path).some(w => { const i = left.indexOf(w); if (i >= 0) left.splice(i, 1); return i < 0; }); }
  // The tab knows this version of the file now: what it writes next is written over it.
  function knownDisk(path, f, disk) {
    api.restoreFileVersion(path, { mtime: disk.mtime, hash: disk.hash, encoding: disk.encoding, lineEnding: disk.lineEnding, mixedLineEndings: disk.mixedLineEndings });
    f.saved = f.original = disk.text;
    delete f.conflict;
  }
  // The text beside its marks: what the page shows of it is made anew.
  function textTaken(path) {
    if (path !== S.cur) return;
    countText();
    if (S.panel === "files") renderSide();       // the outline
    renderLive(false, true);
  }
  function take(path, f, r, mine) {
    const editor = S.editor, anew = r.share > num("outsideWholeFilePercent"), marked = setting("outsideMarks") !== "0", both = r.marks.filter(m => m.kind === "both"), offer = f.anew;
    f.text = r.text;
    if (editor.outside) editor.outside.take(path, r.edits, marked && !anew ? r.marks : both, mine);
    else if (path === S.cur && r.text !== mine) { const at = editor.selection().from; showText(path); editor.setSelection(Math.min(at, r.text.length)); }
    // the offer goes back to the text before the first of several changes
    if (r.edits.length) f.anew = editor.outside && marked && (anew || offer) && !both.length ? { was: offer ? offer.was : mine, share: Math.max(r.share, offer ? offer.share : 0) } : null;
    textTaken(path);
  }
  // Only the plain text box asks, where both changed the same lines: it cannot show two versions.
  function resolveConflict(load) {
    const f = file(), disk = f?.conflict;
    if (!disk) return;
    knownDisk(S.cur, f, disk);
    if (load) { f.text = disk.text; S.editor.forgetDocument(S.cur); showText(S.cur); textTaken(S.cur); }
    renderTabs(); saveSoon();
  }
  // true: the notice or the text is another one now; null: the server does not answer.
  async function checkFileDisk(p, f, saveRefused = false) {
    const since = f.saved;
    let disk, lost = null; try { disk = await api.peekFile(p); } catch (e) { lost = { 404: "gone", 415: "noText" }[e.status]; if (!lost) return e.status ? undefined : null; }
    if (S.files[p] !== f || !S.tabs.includes(p) || f.saved !== since || (f.saving && !saveRefused)) return;
    if (lost) { const news = f.lost !== lost; f.lost = lost; return news; }
    if (!disk) return;
    const back = !!f.lost; delete f.lost;
    disk = { ...disk, text: asText(disk.text) };
    if (p === S.cur && !saveRefused && S.editor.composing?.()) return back;        // the next look takes it
    const mine = p === S.cur ? S.editor.getText() : f.text;
    if (f.unsure?.includes(disk.text)) { delete f.unsure; knownDisk(p, f, disk); return true; }        // no other program: a write of this tab arrived though no answer came
    if (disk.text === f.saved) { const had = !!f.conflict; knownDisk(p, f, disk); return had || back; }
    const r = AppMerge.merge(f.saved, mine, disk.text, S.editor.outside?.marks(p) || []);
    if (!S.editor.outside && r.marks.some(m => m.kind === "both")) { f.conflict = disk; return true; }
    knownDisk(p, f, disk);
    take(p, f, r, mine);
    return true;
  }
  // Explained once to each person: a line above the text, the first time something that is not obvious matters. It stays until a button is pressed, and the notice below goes before it.
  // `holds`: whether it is still so. The sentence names the key in force, which the person may have changed or taken away.
  const wholeWords = () => titleOf("file.buildWhole") + (keyLabel("file.buildWhole") ? " (" + keyLabel("file.buildWhole") + ")" : ", in the menu beside Build,");
  const HINTS = {
    "main-stays": path => ({ holds: !!S.project.main && S.project.main !== path && !S.project.mainPinned, icon: "pin", head: S.project.main + " stays the main document.",
      text: ` Saving ${path} does not change what ${wholeWords()} makes.`, act: "Use " + path, run: () => pinMain(path) }),
    "part-only": path => { const all = (S.files[path] || {}).whole; return { holds: !!all && all !== path, icon: "file", head: "Build made this part only.",
      text: ` ${wholeWords()} makes ${all}.`, act: "Build " + all, run: () => runBuild(true) }; },
  };
  function hint(id, path) { if (S.hintsSeen && !S.hintsSeen.includes(id) && !S.hint) { S.hint = { id, path }; renderHint(); } }
  function hintSeen(id) { S.hintsSeen.push(id); S.hint = null; renderHint(); api.seeHint(id).catch(() => {}); }
  function renderHint() {
    const h = S.hint, box = $("#hint"); let now = h && h.path === S.cur ? HINTS[h.id](h.path) : null;
    if (now && !now.holds) now = S.hint = null;
    box.hidden = !now; const says = now ? now.head + now.text : ""; if (box.dataset.says === says) return;
    box.dataset.says = says; if (!now) { box.replaceChildren(); return; }
    const button = (label, run) => { const b = el("button", { type: "button", className: "btn", textContent: label }); b.addEventListener("click", run); return b; };
    const words = el("span", {}, el("b", {}, now.head), now.text); words.setAttribute("role", "status");
    box.replaceChildren(el("div", {}, icon(now.icon), words), button(now.act, () => { hintSeen(h.id); now.run(); }), button("Got It", () => hintSeen(h.id)));
  }
  // A file was saved. Only while nobody has read the line: would pdfmd's rule take this file as the main document now?
  async function mainStays(path) {
    if (!S.hintsSeen || S.hintsSeen.includes("main-stays") || S.hint || !isDocument(path) || setting("mainDocument") !== "keep" || S.project.mainPinned || path === S.project.main) return;
    const whole = (S.files[path] || {}).whole; if (whole && whole !== path) return;                 // a part: it is not the main document anyway
    const p = await api.project().catch(() => null); if (p && p.mainByRule === path && p.main !== path) { S.project = p; hint("main-stays", path); }
  }
  // The notice over the text: lines that both changed, a file that was written anew, or the plain box's question. And the count in the status bar.
  function renderNotice() {
    renderHint();
    const f = file(), box = $("#outsideNotice"), n = f && !f.view ? outsideOf(S.cur) : { taken: 0, both: 0 }, all = n.taken + n.both, name = S.cur;
    const count = $("#stOutside"); count.hidden = !all; count.textContent = all === 1 ? "1 change from outside" : all + " changes from outside";
    let says = "", buttons = [];
    if (f?.conflict) { says = `You and another program changed the same lines of ${name}.`; buttons = [["Keep Mine", () => resolveConflict(false)], ["Load from Disk", () => resolveConflict(true)]]; }
    else if (f?.lost) { says = name + LOST[f.lost] + "." + ONLY_HERE; buttons = [[f.lost === "gone" ? "Write It Again" : "Keep Mine", () => writeLost(name, f)], ["Close Tab", () => closeTab(name, true)]]; }
    else if (n.both) {
      says = n.both === 1 ? "You and another program changed the same lines. Yours are in the text, the other ones stand under them." : `You and another program changed the same lines in ${n.both} places. Yours are in the text, the other ones stand under them.`;
      buttons = [["Show", () => S.editor.outside.next("both")]];
    } else if (f?.unsaved && isDirty(f)) {
      says = `${name} is not saved: ${f.unsaved}.` + (num("autosaveDelayMs") > 0 && num("autosaveRetryMs") > 0 ? " It is tried again by itself." : ""); buttons = [["Try Again", save]];
    } else if (f?.anew) {
      says = `Another program wrote most of ${name} anew (${f.anew.share} %).`;
      const done = run => () => { const { was } = f.anew; f.anew = null; run(was); renderTabs(); };
      buttons = [["Compare", done(was => { S.editor.outside.take(name, [], AppMerge.merge(was, was, f.text).marks); S.editor.outside.next("taken"); })],
        ["Put Back", done(was => { S.editor.outside.take(name, [{ from: 0, to: f.text.length, put: was }], []); f.text = was; textTaken(name); saveSoon(); })], ["Dismiss", done(() => {})]];
    }
    box.hidden = !says;
    if (box.dataset.says === says && says && S.noticeOf === f) return;
    box.dataset.says = says; S.noticeOf = f;
    box.replaceChildren(el("span", { textContent: says }), ...buttons.map(([label, run]) => { const b = el("button", { type: "button", className: "btn", textContent: label }); b.addEventListener("click", run); return b; }));
    box.firstChild.setAttribute("role", "status");
  }
  function withOutside(run) { const n = outsideOf(S.cur); if (n.taken + n.both) run(S.editor.outside); else toast("No changes from outside in this file"); }
  $("#stPos").addEventListener("click", goToLine);
  $("#stEnds").addEventListener("click", endsMenu);
  $("#stEncoding").addEventListener("click", encodingMenu);
  $("#stOutside").addEventListener("click", e => showAt(e.currentTarget, ["edit.nextChange", "edit.keepChanges", "edit.putBackChanges"].map(id => ({ label: titleOf(id), keys: keyLabel(id), run: COMMANDS[id] }))));
  async function checkDisk() {
    if (S.checkingDisk || document.body.inert) return;
    S.checkingDisk = true;
    try {
      let changed = false;
      for (const p of [...S.tabs]) {
        const f = S.files[p];
        if (f && !f.view && !f.saving && await checkFileDisk(p, f)) changed = true;
      }
      if (changed) { renderTabs(); saveSoon(); }              // a file that is back, or was merged: what waited for that is saved
    } finally { S.checkingDisk = false; }
  }
  function scheduleDiskCheck() {
    clearTimeout(S.diskTimer);
    const delay = num("diskCheckMs");
    if (delay > 0) S.diskTimer = setTimeout(async () => { await checkDisk(); scheduleDiskCheck(); }, delay);
  }
  window.addEventListener("focus", () => { if (S.project) { checkDisk(); findPdf(); } });
  COMMANDS.checkDisk = () => checkDisk();
  window.appCommand = name => { const c = COMMANDS[NAMES[name] || name]; if (!c) return false; c(); return true; };
  window.appHas = name => (NAMES[name] || name) in COMMANDS;
  function anyDirty() { return S.tabs.some(p => { const f = S.files[p]; return f && !f.view && (p === S.cur ? S.editor.getText() !== f.saved : isDirty(f)); }); }
  function nativeState() { return { type: "state", project: S.project.name, main: S.project.main, cur: S.cur, tabs: S.tabs.length, dirty: window.appDirty(), building: !!S.building, checked: Object.keys(CHECKED).filter(id => CHECKED[id]()),
    ...(hostTabs() ? { open: S.tabs.map(p => ({ path: p, dirty: S.files[p].view ? unsavedMarks(p) : isDirty(S.files[p]), conflict: waits(p) })), look: topColours() } : {}) }; }
  // The Mac's window has no title bar of its own: the page's bar is it. {left, right: the room its buttons take, height}; null in a full screen, where they are away.
  window.appFrame = room => {
    const style = document.documentElement.style; document.body.classList.toggle("framed", !!room);
    for (const [name, value] of [["--frame-left", room?.left], ["--frame-right", room?.right], ["--bar", room?.height]]) if (value > 0) style.setProperty(name, value + "px"); else style.removeProperty(name);
  };
  // An empty place of the bar moves the window; two presses do what the system says they do (zoom, or into the Dock).
  $("#topbar").addEventListener("mousedown", e => {
    const free = !e.target.closest("button, .tab, #pdfAge");
    if (!free || e.button || !window.NATIVE || !document.body.classList.contains("framed")) return;
    e.preventDefault(); window.NATIVE.post({ type: "bar", twice: e.detail === 2 });
  });
  $("#tabs").addEventListener("wheel", e => { if (!e.deltaX && e.deltaY && !e.ctrlKey) { e.currentTarget.scrollLeft += e.deltaY; e.preventDefault(); } }, { passive: false });
  window.appSay = (message, stays) => toast(message, stays ? 2 ** 31 - 1 : 6000);        // what the window has to say: its title bar shows no words
  // The colours of the top row, for a window that draws its title bar in them. They change with the look alone.
  function topColours() {
    const look = document.documentElement.dataset.look;
    if (topColours.of !== look) {
      const css = getComputedStyle(document.documentElement), of = name => css.getPropertyValue("--" + name).trim();
      topColours.of = look; topColours.are = { dark: look === "dark", back: of("bg2"), text: of("fg"), dim: of("dim"), line: of("line"), accent: of("accent") };
    }
    return topColours.are;
  }
  function reportState() {
    if (!window.NATIVE || !S.project) return;
    const st = JSON.stringify(nativeState());
    if (st !== reportState.last) { reportState.last = st; window.NATIVE.post(JSON.parse(st)); }
  }

  function tips() { $$("[data-tip]").forEach(b => { const id = b.dataset.tip; b.title = titleOf(id) + (keyLabel(id) ? " (" + keyLabel(id) + ")" : ""); }); }

  // ---------- the result beside a native text (`#result`) -----------------------------------------------------------------------
  // A native window (the Mac's editor) shows this page in its result pane: the live view alone. The text is in the window, so the window hands over the text, the selection and the
  // first line on the screen (`appResult`), and the page tells it which lines are under the pointer, which line was double-clicked and which file a link names. One view and one
  // rule for matching lines, whatever holds the text.
  async function startResult() {
    document.body.classList.add("preview-only", "result");
    const tell = m => { if (window.NATIVE) window.NATIVE.post(m); };
    let text = "", sel = { from: 0, to: 0 }, first = null, busy = false, again = false, marked = "[]", blocks = [];
    [S.project, S.settings, S.syntaxes] = await Promise.all([api.project(), api.settings(), api.syntaxes()]);
    window.appColours = colourText; colourText(window.__colophonColours);
    S.editor = {
      kind: "native", getText: () => text, selection: () => sel, lineCount: () => linesOf(text).length, setSelection() {}, focus() {},
      scrollTo: line => tell({ type: "line", line }), openFile: path => tell({ type: "open", path }),
      decorate: marks => { const now = JSON.stringify(marks); if (now !== marked) { marked = now; tell({ type: "marks", marks }); } },
    };
    // the block that holds the line is put at the top of the view, as far in as the line is
    const follow = () => { if (first !== null) AppTogether.show($("#liveView"), blocks, first); };
    // the other way: the window is told what is at the top when the view was moved here
    const together = AppTogether.start({ view: $("#liveView"), text: el("div"), blocks: () => blocks, on: () => !busy,
      editor: () => ({ topPlace: () => null, showPlace: place => { first = place; tell({ type: "top", line: place === Infinity ? 0 : place }); } }) });
    async function draw() {
      if (busy) { again = true; return; }
      busy = true;
      do { again = false; await renderLive(); } while (again);          // typing goes on while pandoc works: only the last text matters
      busy = false;
      blocks = $$("#live [data-pos]").map(node => ({ node, lines: blockLines(node) })).filter(b => b.lines);
      follow();
      tell({ type: "drawn", path: S.cur, seconds: (api.lastRender || {}).seconds || 0, problem: $("#liveBanner").hidden ? "" : $("#liveBanner").textContent });
    }
    window.appResult = {
      text(path, now) {
        if (path !== S.cur) { $("#live").textContent = ""; $("#liveView").scrollTop = 0; first = null; }
        marked = "[]";                                    // the window takes its marks away when its text changes
        S.cur = path; text = now; S.files = { [path]: { text, saved: text, original: null } };
        return draw();
      },
      select(from, to) { sel = { from, to }; mirror(sel); },
      line(n) { first = n; together.caretMoved(); if (!busy) follow(); },
    };
    tell({ type: "ready" });
  }

  // ---------- start ---------------------------------------------------------------------------------------------------------------
  async function start() {
    if (location.hash === "#preview") {                              // the preview in its own browser tab: it only listens
      document.body.classList.add("preview-only"); const ch = new BroadcastChannel("app-preview"); $("#live").innerHTML = "<p class='dim'>Waiting for the editor page …</p>";
      ch.onmessage = e => { $("#live").innerHTML = e.data.html; }; ch.postMessage({ hello: true }); return;
    }
    if (location.hash === "#result") return startResult();
    S.channel = new BroadcastChannel("app-preview"); S.channel.onmessage = e => { if (e.data.hello && S.lastHtml) S.channel.postMessage({ html: S.lastHtml }); };
    let commands;
    [S.project, S.schema, S.settings, S.exports, S.syntaxes, S.fileIcons, commands] = await Promise.all([api.project(), api.settingsSchema(), api.settings(), api.exports(), api.syntaxes(), api.fileIcons(), api.commands()]);
    takeCommands(commands);
    useKeys(window.__colophonKeys || api.store.get("shortcuts", {}));
    window.appKeys = own => { useKeys(own); tips(); buildHint(); };
    const asks = AppAttach.start({ api, setting, num, ask, toast, dialog: $("#dialog"), document: () => S.cur, place, added: listAnew,
      selected: () => { const { from, to } = S.editor.selection(); return S.editor.getText().slice(from, to); } });
    S.asks = { "insert.image": asks.image, "insert.table": asks.table };
    S.together = AppTogether.start({ view: $("#liveView"), text: $("#editor"), editor: () => S.editor, blocks: blocksNow,
      on: () => flag("scrollTogether") && S.layout === "split" && S.view === "html" && S.renderedFor === S.cur && !!file() && !file().view });
    S.hintsSeen = await api.hints().catch(() => null);                          // null: an older server, which cannot remember it
    window.appColours = colourText; colourText(window.__colophonColours);
    mountEditor(""); markLook(); if (window.__colophonFrame) window.appFrame(window.__colophonFrame);
    $("#createFirstFile").onclick = () => newFile().catch(e => toast(e.message));
    $("#chooseMain").onclick = chooseMain;
    $$("#menus .menu").forEach(b => { b.onclick = () => showAt(b, menuItems(b.dataset.menu)); b.onmouseenter = () => { if (opener && opener !== b && opener.dataset.menu) b.onclick(); }; });
    $("#sideBtn").onclick = COMMANDS["view.sidePanel"]; $("#resultBtn").onclick = COMMANDS["view.preview"]; $("#buildFirst").onclick = () => runBuild();
    $("#newTabBtn").onclick = () => COMMANDS["file.newTab"]();
    $("#menuBtn").onclick = e => showAt(e.currentTarget, $$("#menus .menu").map(b => ({ label: b.textContent, sub: menuItems(b.dataset.menu) })));
    $("#insertBtn").onclick = e => showAt(e.currentTarget, menuItems("insert"));
    $$("#rail button[data-panel]").forEach(b => b.onclick = () => (S.sideOpen && S.panel === b.dataset.panel ? setSide(false) : setPanel(b.dataset.panel)));
    $("#side").addEventListener("contextmenu", e => { if (!e.target.closest("input, textarea, select") && !String(getSelection())) e.preventDefault(); });
    $("#leaveFocus").onclick = () => setLayout("split");
    $$("#viewSeg button").forEach(b => b.onclick = () => setView(b.dataset.view));
    $("#buildBtn").onclick = e => runBuild(e.shiftKey); $("#buildMore").onclick = buildMenu;
    tips();
    document.addEventListener("keydown", onKey, true);
    new MutationObserver(() => reportState()).observe(document.documentElement, { attributes: true, attributeFilter: ["data-look"] });
    $("#menus").hidden = !!(window.NATIVE && window.__colophonMenuBar);         // the Mac's menu bar has the same commands
    $("#insertBtn").hidden = !$("#menus").hidden;
    drag($("#splitSide"), ev => { const w = Math.max(160, Math.min(520, ev.clientX)); document.documentElement.style.setProperty("--side", w + "px"); });
    drag($("#splitWork"), ev => { const r = $("#work").getBoundingClientRect(); const p = Math.max(20, Math.min(80, (stacked() ? (ev.clientY - r.top) / r.height : (ev.clientX - r.left) / r.width) * 100)); document.documentElement.style.setProperty("--split", p + "%"); });
    document.body.dataset.focusButton = flag("focusLeaveButton") ? "on" : "off";
    setLayout(api.store.get("layout", "split")); setView("html"); const open = api.store.get("side", true); setPanel("files"); setSide(open);          // setPanel opens the side and stores that
    showProjectStart(); tellLost();
    const front = await openLast();
    const first = front || S.project.main || (!S.project.mainCandidates?.length && (S.project.tree.find(n => n.kind === "markdown") || S.project.tree[0])?.name);
    const asked = new URLSearchParams(location.search).get("open");          // the Mac app opens the page on the file that was in its editor window
    if (!(asked && await window.appOpen(asked)) && first) await window.appOpen(first);
    S.tabsKept = ""; keepTabs();
    if (!S.cur) { renderTabs(); refreshAll(); $("#liveWait").hidden = true; }
    $("#stCore").hidden = await api.live(); $("#stCore").textContent = (await api.live()) ? "core: pdfmd --serve" : "core: fixtures (prototype)";             // what the page really runs on
    if (window.NATIVE) window.NATIVE.post({ type: "ready", live: await api.live() });
    if (await api.live()) scheduleDiskCheck();
    $("#checkBadge").textContent = (await api.checks()).items.length;
  }
  start();
  window.__app = S;    // for the self-test only
  if (location.hash.startsWith("#selftest")) document.head.append(el("script", { src: "js/selftest.js" }));
})();
