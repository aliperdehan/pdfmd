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
  const editableFolder = () => !!window.__colophonHost?.editableFolder;
  const tabKeys = () => editableFolder() ? Array.from({ length: 9 }, (_, i) =>
    S.commands.commands["window.tabs"].winNumbers + "+" + (i + 1)) : [];
  const defaults = () => {
    const commands = S.commands.commands;
    if (!editableFolder()) return commands;
    const id = "file.openFolder";
    const checked = AppKeys.inForce(commands, keyIds(), shell(), MAC, tabKeys());
    return checked.refused[id] !== undefined ? commands :
      { ...commands, [id]: { ...commands[id], win: window.__colophonHost.openFolderLabel } };
  };
  function force(own) {
    const reserved = tabKeys();
    const result = AppKeys.inForce(defaults(), keyIds(), editableFolder() ? own : { ...own, ...shell() }, MAC, reserved);
    for (const id of Object.keys(result.refused)) {
      if (reserved.includes(result.refused[id])) result.refused[id] = "window.tabs";
    }
    return result;
  }
  function useKeys(own) { S.own = own; S.force = force(own); S.keys = pageKeys(); }
  const browserKeeps = key => !window.NATIVE && /^(ctrl|meta|ctrl\+shift|shift\+meta)\+([NTW]|Tab)$/.test(key);      // a browser never hands these over
  const keyLabel = id => (browserKeeps(keyOf(id)) ? "" : AppKeys.label(keyOf(id), MAC));
  const PLATFORM = "browser";    // the platform this page runs as: rows whose `platforms` lack it are hidden. "browser" in the apps too: a row for the Mac alone belongs to the Mac's own Settings window, and would do nothing here

  const S = { project: null, files: {}, tabs: [], cur: null, panel: "files", layout: "split", view: "html", settings: {}, schema: [], exports: [],
              engine: "", editor: null, renderTimer: 0, renderedFor: "", liveStatus: "idle", lastSide: "text", building: false, sideTab: "General", searchQ: "",
              left: Object.create(null), edits: 0, pdf: null, notes: Object.create(null), heads: Object.create(null), asks: {}, deleted: [], changes: 0 };      // where the caret was in the files that were closed

  // ---------- small helpers ----------------------------------------------------------------------------------------------------
  function toast(msg, ms = 2600) { const t = $("#toast"); t.textContent = msg; t.hidden = false; clearTimeout(toast.t); toast.t = setTimeout(() => (t.hidden = true), ms); }
  const setting = k => S.settings[k];
  const flag = k => setting(k) === "1";
  const num = k => +setting(k);
  const file = () => S.files[S.cur];
  const outsideTab = () => !!file()?.outside;
  const outsideKey = target => "/outside:" + target;
  const refuseOutside = () => { if (outsideTab()) { toast(S.words.mdzLink.readOnly); return true; } return false; };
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
    document.body.classList.remove("inline");
    S.editor = createEditor(kind, $("#editor"), initial || "", true);
    S.editor.onChange(onEdit);
    S.editor.onSelection(onSelection);
    S.editor.onScroll(() => S.together?.textScrolled());
    setIndent(); sizeText(); spaceText(); setPairs(); S.editor.setReadOnly?.(!!S.mdz?.readOnly() || outsideTab());
    if (!S.find) S.find = AppFindBar($("#find"), {
      editor: () => S.editor, ticksHost: () => $("#editor"), readable: () => !!file() && !file().view, locked: () => !!S.mdz?.refuse() || refuseOutside(),
      num, label: keyLabel, words: () => S.words?.find || {},
      live: {
        sheets: () => {
          if (!file() || file().view) return "none";
          const hasLive = kindOf(S.cur) === "markdown" && S.liveStatus !== "failed" && S.liveStatus !== "stopped";
          if (S.layout === "split" && S.view === "html" && hasLive) return "both";
          if (S.layout === "preview" && S.view === "html" && hasLive) return "live";
          return "text";
        },
        rendering: () => S.liveStatus === "rendering" || !!S.renderTimer,
        root: () => $("#live"), view: () => $("#liveView"), ticksHost: () => $("#previewBody"),
        blockLines,
        showBoth: () => { if (S.layout !== "split") setLayout("split"); if (S.view !== "html") setView("html"); },
        restTogether: () => S.together?.rest(),
        lastSide: () => S.lastSide,
      },
    });
    S.editor.outside?.onChange(() => { if (waiting() !== drawTabs.waiting) renderTabs(); else { renderNotice(); reportState(); } saveSoon(); });
    applySyntax(S.cur);
  }
  // The syntax of a file: the table's `extensions` decide (a file no syntax claims is Markdown); the engine is the editor component's (syntax/engine.js).
  function applySyntax(path) {
    const named = S.files[path]?.outsideName || path;
    if (S.syntaxes && window.AppSyntax) S.editor.setSyntax(S.syntaxes, window.AppSyntax.syntaxFor(S.syntaxes, named || "x.md"));
  }
  // The text of an open file in the editor. A text the editor does not know yet starts without colours, so the syntax goes with it every time.
  function showText(path) { document.body.classList.remove("inline"); S.editor.setText(S.files[path].text, path); applySyntax(path); }
  // A file's text as an editor holds it: every kind of line break is one character there (the server keeps the file's own). A file that is only opened is no change then.
  const asText = text => text.replace(/\r\n?/g, "\n");
  function switchEditorKind(kind) {
    const waiting = kind !== "codemirror" && S.tabs.find(p => outsideOf(p).both);       // the plain box cannot show the other program's version of a line
    if (waiting) { S.settings.editorKind = "codemirror"; api.setSetting("editorKind", "codemirror"); toast("First choose between your lines and the other program's in " + waiting, 4500); return; }
    if (kind !== "codemirror" && S.layout === "inline") setLayout("editor");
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
  const kindOf = path => S.files[path]?.outsideKind || (S.project.tree.find(n => n.name === path) || {}).kind || (/\.(png|jpe?g|gif|svg|webp)$/i.test(path) ? "image" : /\.pdf$/i.test(path) ? "pdf" : "text");
  // A picture or a PDF is shown, not edited: the viewer takes the editor's place (the editor keeps the text of the tab it was on).
  async function showViewer(path, kind) {
    const v = $("#viewer"), editor = $("#editor");
    wordPanel?.leave();
    if (kind !== "convert") v.querySelector(".convertTab")?.pausePreview();
    v.hidden = !path; editor.hidden = !!path;
    if (!path) return;
    v.textContent = ""; v.className = kind === "pdf" ? "pdf" : "";
    if (kind === "convert") { v.append(S.files[path].panel); return; }
    if (kind === "foreign") { await showForeign(path, v); return; }
    if (kind === "word") { wordActions().show(v, path); return; }
    if (kind === "binary" || kind === "external") { showBinary(path, v); return; }
    const f = S.files[path], url = f?.outside ? f.outsideUrl : await api.rawUrl(path);
    if (path !== S.cur) return;                  // another tab was chosen meanwhile
    if (url && kind === "pdf" && !f.plain) { const pdf = f.pdf || openPdf(path, url); v.append(pdf.box); pdf.shown(); return; }
    if (!url) v.append(el("div", { className: "dim" }, "This file is shown only in the app with a project folder (the demo has no " + (kind === "pdf" ? "PDF" : "picture") + ")."));
    else v.append(kind === "image" ? el("img", { src: url, alt: f?.outside ? f.outsideName : path }) : el("iframe", { src: url, title: f?.outside ? f.outsideName : path }));
  }
  // The page's own viewer (js/pdfview.js), kept with its tab: its marks can be undone as long as the tab is open. Not enumerable: a checkpoint is JSON.
  function openPdf(path, url) {
    const f = S.files[path], again = plain => { f.pdf?.close(); f.pdf = null; f.plain = plain; if (S.cur === path) showViewer(path, "pdf"); };
    const pdfApi = f.outside ? { ...api, pdfState: async () => null } : api;
    Object.defineProperty(f, "pdf", { configurable: true, enumerable: false, writable: true, value: AppPdf.open({ path: f.outside ? f.outsideName : path, api: pdfApi, setting, toast, pickerWords: S.words, words: S.words.front, openText: p => window.appOpen(p), store: api.store,
      bytes: async () => { const r = await fetch(url, { credentials: "same-origin", cache: "no-store" }); if (!r.ok) throw new Error((await r.json().catch(() => ({}))).error || "the server answered " + r.status); return new Uint8Array(await r.arrayBuffer()); },
      changed: () => { if (f.pdf?.dirty()) changedHere(); if (S.files[path] === f) renderTabs(); }, locked: () => !!S.mdz?.readOnly() || !!f.outside, openCopy: p => openFile(p).catch(e => toast(e.message)), reopen: () => again(false), plain: () => again(true) }) });
    return f.pdf;
  }
  const pdfHere = () => file()?.pdf || null, unsavedMarks = p => !!S.files[p]?.pdf?.dirty();
  // A Word file, an archive: no text in any encoding. A window can hand it to its own app; a page in a browser cannot.
  const opensFiles = () => !!window.NATIVE && (!window.__colophonHost || !!window.__colophonHost.openFiles);
  // Not from an archive that is open to read only: the other program would write into its working folder.
  function openInItsApp(path) { if (!S.mdz?.refuse()) window.NATIVE.post({ type: "openFile", path }); }
  let wordPanel;
  function wordActions() {
    return wordPanel ||= AppWord.create({ S, api, el, toast, convert, busy, logLine, openFile, dropTab, isDirty, unsaved,
      refresh: async () => { S.project = await api.project(); renderSide(); },
      own: opensFiles() ? openInItsApp : null });
  }
  function showBinary(path, v) {
    const open = el("button", { type: "button", className: "btn", textContent: "Open in Its Own App", onclick: () => openInItsApp(path) });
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
  const viewerKind = kind => ["image", "pdf", "word", "external", "binary", "foreign", "convert"].includes(kind);
  async function openFile(path, line) {
    let kind = S.files[path]?.view || kindOf(path), likely = "";
    if (!S.files[path] && !viewerKind(kind)) {
      try { const text = asText((await api.readFile(path)).text); S.files[path] = opened({ text, saved: text, sel: Math.min(S.left[path] || 0, text.length), original: text }); }
      catch (e) { if (e.status !== 415 || !api.readAs) throw e; kind = e.code === "binary" ? "binary" : "foreign"; likely = e.answer?.likely; }
    }
    if (viewerKind(kind)) {
      if (S.cur && S.files[S.cur] && !S.files[S.cur].view) { S.files[S.cur].text = S.editor.getText(); S.files[S.cur].sel = S.editor.selection().from; }
      S.files[path] = S.files[path] || { view: kind, text: "", saved: "", sel: 0, original: "", ...(kind === "foreign" ? { encoding: likely || "iso-8859-1" } : {}) };
      if (!S.tabs.includes(path)) S.tabs.push(path);
      S.cur = path; S.find?.shown(); showCounts(); await showViewer(path, kind); renderTabs(); renderSide(); refreshAll(); if (kind !== "convert" && !S.files[path].outside) listAnew(path);
      return;
    }
    await showViewer(null);          // after the read: a file that is refused leaves the window as it was
    if (S.cur && S.files[S.cur] && !S.files[S.cur].view) { S.files[S.cur].text = S.editor.getText(); S.files[S.cur].sel = S.editor.selection().from; }
    if (!S.tabs.includes(path)) S.tabs.push(path);
    S.cur = path;
    showText(path);
    S.editor.setReadOnly?.(!!S.mdz?.readOnly() || !!S.files[path]?.outside);
    S.editor.setSelection(S.files[path].sel || 0);
    if (line) S.editor.scrollTo(line);
    S.find?.shown();
    renderTabs(); renderSide(); refreshAll(); S.editor.focus();
    if (!S.files[path]?.outside) { learnWhole(path).then(findPdf); listAnew(path); }
  }
  async function newFile() {      // a new empty file as a new tab of the project (the native command T)
    if (S.mdz?.refuse()) return;
    let n = 1, name = "untitled.md"; while (S.files[name] || S.project.tree.some(t => t.name === name)) name = "untitled-" + (++n) + ".md";
    await api.createFile(name);
    S.project = await api.project();
    showProjectStart();
    await openFile(name);
  }

  function showProjectStart() {
    $("#noFile").hidden = !!S.cur || !S.project.tree.length;
    $("#projectEmpty").hidden = S.project.tree.length !== 0;
    const candidates = S.single || S.project.main ? [] : (S.project.mainCandidates || []);
    const why = $("#mainWhy"), archive = S.project.mdz;
    $("#projectTie").hidden = !candidates.length || !!archive && !!S.cur;          // an .mdz whose first file is missing can still be read: its chooser waits for a window without a file
    why.hidden = !archive; why.textContent = archive ? S.project.mainWhy + "." : "";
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
    if (f && !f.view && !f.outside) {
      f.closing = true;
      try { if (!await mayClose(path, f, told)) return; } finally { f.closing = false; }
      if (S.files[path] !== f) return;            // the server was replaced meanwhile: the tab holds another copy, which was not asked about
      S.left[path] = path === S.cur ? S.editor.selection().from : f.sel;
    }
    if (f?.pdf) {
      if (!f.outside) {
        f.closing = true;
        try { if (!await f.pdf.save() && !confirm(path + " has marks that are not saved. Close it anyway?")) return; } finally { f.closing = false; }
        if (S.files[path] !== f) return;
      }
      f.pdf.close();
    }
    if (f?.view === "convert") f.panel.dispose();
    dropTab(path);
  }
  function dropTab(path) {
    S.editor.forgetDocument(path);
    delete S.files[path];                         // the next open reads it again
    S.tabs = S.tabs.filter(p => p !== path);
    if (S.cur === path) { S.cur = null; if (S.tabs.length) openFile(S.tabs[S.tabs.length - 1]); else { S.editor.setText("", null); S.find?.shown(); renderTabs(); refreshAll(); renderSide(); $("#live").textContent = ""; banner(""); } }
    else renderTabs();
  }
  // ---------- a file goes to the bin and comes back ----------
  // Its newest text is saved first, so that the bin has it, and no other tab is. The server says whether there is anything in the file; an empty one goes
  // without a question. Undo brings the last one back, as long as nothing was typed or marked since: from then on it is the text's own again.
  const fill = (text, values) => text.replace(/\{\{(\w+)\}\}/g, (_, key) => values[key]);
  let undoing = false, undoHeld = false;
  const changedHere = () => { S.deleted = []; S.changes++; };
  async function deleteFile(path) {
    if (S.mdz?.refuse()) return;
    const f = S.files[path], text = !!f && !f.view, w = S.words.files, says = { name: path, undo: keyLabel("edit.undo") };
    // what is nowhere but in this tab: a text whose file is no text any more, or the other program's lines
    const only = () => !text ? "" : f.lost ? path + LOST[f.lost] + "." : f.conflict || outsideOf(path).both ? fill(w.choose, says) : "";
    if (text) {
      await checkFileDisk(path, f, true); if (only()) { toast(only(), 5000); return; }
      if (path === S.cur) f.text = S.editor.getText();
      if (isDirty(f) && !await writeTab(path, f, f.text)) { if (only()) toast(only(), 5000); return; }
    }
    if (f?.pdf && !await f.pdf.save()) { toast(fill(w.marks, says), 5000); return; }
    let gone, changes;
    for (let sure; !gone;) {
      if (only()) { toast(only(), 5000); return; }
      changes = S.changes;
      try { gone = await api.deleteFile(path, sure); } catch (e) {
        if (e.code !== "sure") { toast(e.message, 5000); return; }
        if (sure) { toast(fill(w.changed, says), 5000); return; }
        if (!await ask(fill(w.ask, says), fill(w.askMore, says), [["yes", w.move]], true)) return;
        sure = e.answer.hash;
      }
    }
    if (path === S.cur && text) f.text = S.editor.getText();
    const stays = text ? isDirty(f) || f.conflict || f.lost === "noText" || outsideOf(path).both : unsavedMarks(path);        // changed meanwhile: the tab stays and says that its file is gone
    const open = S.files[path] === f && f && !stays, back = changes === S.changes;
    if (open) { f.pdf?.close(); dropTab(path); }
    if (back) S.deleted.push({ path, id: gone.back, open });
    S.project = await api.project().catch(() => S.project); showMain();
    toast(fill(back ? gone.bin ? w.moved : w.gone : gone.bin ? w.movedOnly : w.goneOnly, says), 5000);
  }
  async function undoDelete() {
    if (undoing) return;
    undoing = true;
    const last = S.deleted[S.deleted.length - 1], done = () => { S.deleted = S.deleted.filter(d => d !== last); };
    try {
      try { await api.putFileBack(last.id); } catch (e) { if (e.status) done(); toast(e.message, 5000); return; }        // without an answer it can be tried again
      done(); S.project = await api.project().catch(() => S.project); showMain();
      if (last.open) await openFile(last.path);
      toast(fill(S.words.files.back, { name: last.path }));
    } finally { undoing = false; }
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
  const waiting = () => S.tabs.filter(waits).join("\n");
  // whether there are tabs out of sight before and after those that are shown
  function tabsBeyond() { const box = $("#tabs"); box.classList.toggle("before", box.scrollLeft > 1); box.classList.toggle("after", box.scrollWidth - box.clientWidth - box.scrollLeft > 1); }
  function renderTabs() {
    if (!held?.moved) drawTabs();      // a tab that is being dragged is not taken from under the hand: they are drawn when it is let go
    renderNotice(); historyFollows();
    reportState();
    showEnds();
    keepTabs();
  }
  function drawTabs() {
    const box = $("#tabs"), at = box.scrollLeft, least = num("tabNameMin"); box.textContent = ""; drawTabs.waiting = waiting();
    document.body.classList.toggle("first-tab", $("#menus").hidden && !!S.cur && S.tabs[0] === S.cur);
    box.style.setProperty("--least", `calc(${least} * .85ch + 22px)`);          // .85: most letters are narrower than the figure that `ch` measures
    for (const p of S.tabs) {
      const f = S.files[p], on = p === S.cur;
      const label = f.outside ? f.outsideName : f.view === "convert" ? titleOf("file.convert") : p;
      const tip = f.outside ? f.outsidePath : f.view === "convert" ? titleOf("file.convert") : f.lost ? p + LOST[f.lost] : waits(p) ? "You and another program changed the same lines of " + p : p;
      const tab = el("div", { className: "tab" + (on ? " on" : "") + (least > 0 && label.length > least ? " long" : ""), title: tip }, el("span", { className: "name" }, label), f.outside ? "" : waits(p) ? el("span", { className: "dot waits" }, "!") : (f.view ? unsavedMarks(p) : isDirty(f)) ? el("span", { className: "dot" }, "●") : "", el("span", { className: "x", title: "Close" }, icon("close")));
      tab.dataset.path = p; tab.addEventListener("click", e => { if (e.target.closest(".x")) closeTab(p); else if (!on) openFile(p); });
      box.append(tab);
    }
    box.scrollLeft = at; const front = box.querySelector(".on");
    if (front && front.dataset.path !== drawTabs.front) { const b = box.getBoundingClientRect(), t = front.getBoundingClientRect(); const fade = parseFloat(getComputedStyle(box).getPropertyValue("--fade")); box.scrollLeft += t.left < b.left + fade ? t.left - b.left - fade : Math.max(0, t.right - b.right + fade); }      // the tab that came to the front is seen
    drawTabs.front = front?.dataset.path; tabsBeyond();
  }
  // A tab dragged along the row: the others make room as it passes their middle, and it stays there when it is let go. Esc puts it back. A finger scrolls the row instead.
  let held = null;
  function dragTab(e) {
    const tab = e.target.closest(".tab"), box = $("#tabs");
    if (!tab || e.button || e.pointerType === "touch" || e.target.closest(".x") || S.tabs.length < 2) return;
    const tabs = [...box.children], places = tabs.map(t => ({ left: t.offsetLeft, width: t.offsetWidth })), was = tabs.indexOf(tab), mine = places[was], last = places[places.length - 1], from = box.scrollLeft;
    const now = held = { moved: false, x: e.clientX, to: was };
    const place = () => {
      const by = Math.max(places[0].left - mine.left, Math.min(last.left + last.width - mine.left - mine.width, now.x - e.clientX + box.scrollLeft - from)), left = mine.left + by, right = left + mine.width;
      now.to = was;
      tabs.forEach((t, i) => {
        const middle = places[i].left + places[i].width / 2, by = i > was && right > middle ? -1 : i < was && left < middle ? 1 : 0;
        if (t !== tab) { t.style.transform = by ? `translateX(${by * mine.width}px)` : ""; now.to -= by; }
      });
      tab.style.transform = `translateX(${by}px)`;
    };
    const scroll = () => {                       // past an end of the row there may be more: the farther out, the faster
      if (held !== now) return;
      const b = box.getBoundingClientRect(), over = Math.min(0, now.x - b.left) + Math.max(0, now.x - b.right);
      if (over) { box.scrollLeft += over / 4; place(); }
      requestAnimationFrame(scroll);
    };
    const move = ev => {
      now.x = ev.clientX;
      if (!now.moved) {
        if (Math.abs(now.x - e.clientX) <= 3) return;
        now.moved = true; try { box.setPointerCapture(e.pointerId); } catch { /* a press made by a script */ }
        box.classList.add("moving"); tab.classList.add("held"); document.body.classList.remove("first-tab"); scroll();
      }
      place();
    };
    const end = stays => {
      for (const [name, does] of ways) window.removeEventListener(name, does, true);
      held = null; if (!now.moved) return;
      box.classList.remove("moving");
      if (!stays || !window.appMoveTab(tab.dataset.path, now.to)) renderTabs();
    };
    const ways = [["pointermove", move], ["pointerup", () => end(true)], ["pointercancel", () => end(false)], ["blur", ev => { if (ev.target === window) end(false); }],
      ["keydown", ev => { if (now.moved && ev.key === "Escape") { ev.preventDefault(); ev.stopPropagation(); end(false); } }]];
    for (const [name, does] of ways) window.addEventListener(name, does, true);
  }
  // The folder opens with the tabs it had (`reopenTabs`). The server remembers them, as a window's own store belongs to an address that is another one each time.
  function keepTabs() {
    if (S.single || S.tabsKept === undefined) return;                              // not before the last ones are back
    const kept = S.tabs.filter(p => p !== convertTab && !S.files[p]?.outside);
    const front = kept.includes(S.cur) ? S.cur : kept[0] || null;
    const now = JSON.stringify([kept, front]); if (now === S.tabsKept) return;
    S.tabsKept = now; api.keepTabs(kept, front).catch(() => {});       // an older server has no place for them
  }
  async function openLast() {
    const last = flag("reopenTabs") ? await api.lastTabs().catch(() => null) : null;
    await Promise.all((last?.open || []).map(async path => {
      const kind = kindOf(path), seen = viewerKind(kind);
      try { const text = seen ? "" : asText((await api.readFile(path)).text); S.files[path] = seen ? { view: kind, text, saved: text, sel: 0, original: text } : opened({ text, saved: text, sel: 0, original: text }); } catch { /* gone, or no text: it is left out */ }
    }));
    S.tabs = (last?.open || []).filter(path => S.files[path]);
    return S.tabs.includes(last?.front) ? last.front : S.tabs[0];
  }
  // A text that has no place yet (`pdfmd --serve-new`) is kept in a folder of its own. Its first save asks where it belongs: the native window has the system's
  // panel, has pdfmd copy the text and what was put in, and this window goes on there (appMoved).
  const homeless = () => !!S.project?.unsaved && (S.project.tree.some(t => !S.files[t.name] && !(S.alone && S.project.tree.length === 1)) ||
    S.tabs.some(p => p !== convertTab && (S.files[p]?.view || (p === S.cur ? S.editor.getText() : S.files[p].text).trim())));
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
    await saveAll(); await saveMarks();
    if (!S.tabs.length || anyDirty() || S.tabs.some(unsavedMarks)) return null;
    const path = file()?.view ? S.tabs.find(p => !S.files[p].view) || S.tabs[0] : S.cur;
    return { path, name: S.files[path].view ? path : proposedName(path, S.files[path].text) };
  };
  // The text, when it is all there is: a plain editor window can take it as it is. null: there are pictures or other files, which need a place.
  window.appOnlyText = async () => { await saveAll(); S.project = await api.project(); return S.tabs.length === 1 && !file().view && S.project.tree.length === 1 ? S.editor.getText() : null; };
  async function save() {
    if (S.project?.unsaved) { askPlace(); return; }
    if (S.mdz) { await S.mdz.save(); return; }
    const path = S.cur, f = file(); if (f?.pdf) { if (await f.pdf.save()) toast("Saved " + path); return; }
    if (!f || f.view) return;
    if (await saveText(path, f)) toast("Saved " + path);
  }
  async function saveText(path, f) {
    const text = f.text = S.editor.getText(), done = await writeTab(path, f, text);
    renderTabs(); if (!done) return false;
    if (path === S.cur && setting("renderMode") === "watch") renderLive(true);
    return true;
  }
  // ---------- an opened .mdz: js/mdz.js says what the line is and when the file is written; every text and mark goes into its folder first ----------
  function openArchive(state) {
    S.mdz = state ? AppMdz.start({ state, api, ask, toast, draw: showArchive,
      saveTexts: async () => { const f = file(); if (f && !f.view && !f.outside && !await saveText(S.cur, f)) return false; await saveAll(); await saveMarks(); return !anyDirty() && !S.tabs.some(p => !S.files[p]?.outside && (S.files[p]?.lost || unsavedMarks(p))); },
      files: (list, means) => el("div", {}, means + " Allow it only when you trust who sent the file.",
        el("div", { className: "codeFiles" }, list.map(f => el("details", {}, el("summary", {}, (f.kind === "latex" ? "LaTeX in " : "") + f.path), el("pre", {}, f.preview))))),
      allowed: async what => {
        S.editor.setReadOnly?.(S.mdz.readOnly() || outsideTab());
        if (what !== "editing") { S.project = await api.project().catch(() => S.project); renderSide(); }          // files that a program runs by itself are in the folder only now; or the save named another first file
        refreshAll(); S.editor.focus?.();
      } }) : null;
    S.editor?.setReadOnly?.(!!S.mdz?.readOnly() || outsideTab()); showArchive();
  }
  function showArchive() {
    if (!S.mdz) return;
    const now = S.mdz.bar(), box = $("#mdzBar"), status = $("#stMdz"), says = now ? now.kind + now.says : "";
    status.hidden = !S.mdz.dirty(); status.textContent = "Not in " + S.mdz.file() + " yet"; status.title = "Your changes are kept, but the file itself is written only when you save. A click saves it.";
    box.hidden = !now; if (box.dataset.says !== says) {
      box.dataset.says = says;
      const words = el("span", { textContent: now?.says || "" }); words.setAttribute("role", "status");
      box.replaceChildren(...(now ? [icon(now.kind === "protected" ? "lock" : now.kind === "code" ? "code" : "warn"), words, ...now.buttons.map(([label, run]) => { const b = el("button", { type: "button", className: "btn", textContent: label }); b.addEventListener("click", run); return b; })] : []));
    }
    reportState();
  }
  $("#stMdz").addEventListener("click", () => S.mdz?.save());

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
        try { await api.writeFile(path, text); S.mdz?.touched(); f.saved = text; delete f.unsaved; delete f.unsure; mainStays(path); if (/\.tex$/i.test(path)) buildHint(); return true; } catch (e) {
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
      S.mdz?.touched(); f.saved = text; delete f.lost; delete f.unsaved; delete f.unsure;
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
      const f = S.files[p]; if (!f || f.view || f.outside) continue;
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
    const f = file(); if (!f) return; f.ahead = true; changedHere();
    S.edits++; showAge(); besidePanel?.changed();
    f.anew = null;                                // the offer to put back a file that was written anew: it would take this edit out too
    renderTabs(); saveSoon(); S.find?.edited();
    countText();
    const mode = effectiveMode();
    if (mode === "instant") {
      clearTimeout(S.renderTimer);
      if (S.layout === "split" || S.layout === "preview") S.find?.liveRendering?.();
      S.renderTimer = setTimeout(() => renderLive(), num("renderDelayMs"));
    }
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
  const ENDS = { lf: "LF (macOS, Linux)", crlf: "CRLF (Windows)" }, endsHere = () => (S.cur && !file()?.view && !file()?.outside && api.lineEnds ? api.lineEnds(S.cur) : []);
  function showEnds() { const ends = endsHere(); $("#stEnds").textContent = ends.map(e => e.toUpperCase()).join(" + "); $("#stEnds").hidden = !ends.length; showEncoding(); }
  const ENCODINGS = { "utf-8": "UTF-8", "utf-8-sig": "UTF-8 with BOM" }, encodingHere = () => (S.cur && !file()?.view && !file()?.outside && api.encodingOf ? api.encodingOf(S.cur) : "");
  function showEncoding() { const e = encodingHere(); $("#stEncoding").textContent = ENCODINGS[e] || e; $("#stEncoding").hidden = !e; }
  function encodingMenu(e) {
    const here = encodingHere(); if (S.mdz?.refuse()) return;
    showAt(e.currentTarget, Object.entries(ENCODINGS).map(([name, label]) => ({ label, check: name === here, run: () => { if (name === here) return; api.chooseEncoding(S.cur, name); save(); } })));
  }
  function endsMenu(e) {
    const ends = endsHere(); if (S.mdz?.refuse()) return;
    showAt(e.currentTarget, Object.entries(ENDS).map(([end, label]) => ({ label, check: ends.length === 1 && ends[0] === end, run: () => { if (ends.length === 1 && ends[0] === end) return; api.chooseLineEnding(S.cur, end); save(); } })));
  }
  function showCounts() {
    const shown = !file() || !!file().view;        // no file, a picture, a PDF or a file that is only shown: the editor still holds the tab before it
    $("#stPos").hidden = shown;
    const all = !shown && S.counted && { ...S.counted, lines: S.editor.lineCount() }, part = S.chosen, said = n => n.toLocaleString("en");
    for (const [id, key, one] of [["stLines", "lines", "line"], ["stWords", "words", "word"], ["stChars", "characters", "character"]])
      $("#" + id).textContent = all ? (part ? said(part[key]) + " of " : "") + said(all[key]) + " " + (all[key] === 1 ? one : key) : "";
  }
  function banner(msg, all = "") { const b = $("#liveBanner"); b.hidden = !msg; b.textContent = msg || ""; b.title = all; }
  // A CSV file's preview is its table (the same cells a document's `.csv` block would show); another file that is not Markdown has none.
  function renderOther(text) {
    const live = $("#live"); banner("");
    if (/\.csv$/i.test(S.cur)) {
      const rows = AppAttach.rows(text), table = el("table", { className: "csvview" });
      rows.forEach((r, i) => table.append(el("tr", {}, ...r.map(c => el(i === 0 ? "th" : "td", {}, c)))));
      live.textContent = ""; live.append(el("p", { className: "dim small" }, rows.length + " rows"), table);
    } else { live.textContent = ""; live.append(el("p", { className: "dim" }, isDocument(S.cur) ? "No live view of this kind of file: Build shows it as a PDF." : "No preview for this kind of file.")); }
    window.outsidePictures?.(null); webStrip(); S.renderedFor = S.cur; S.lastHtml = live.innerHTML;
  }
  // What a document's own HTML may put into this window: nothing that acts by itself (a redirect, another base for the links, a page or a style sheet from elsewhere) and no
  // script; the server's policy stops scripts too, but not a redirect. The styles of somebody else's .mdz stay out: they could hide the line that says whose it is.
  function harmless(html) {
    const t = document.createElement("template"); t.innerHTML = html;
    for (const e of t.content.querySelectorAll("script, meta, base, link, iframe, frame, object, embed" + (S.project?.mdz?.why ? ", style" : ""))) e.remove();
    for (const e of t.content.querySelectorAll("*")) for (const a of [...e.attributes]) if (/^on/i.test(a.name) || (/^(xlink:)?(href|src|action|formaction)$/i.test(a.name) && /^(javascript|vbscript):/i.test(a.value.replace(/[\x00-\x20]/g, "")))) e.removeAttribute(a.name);
    return t;
  }
  // Pictures from the web: a text asks for none by itself, because whoever keeps them would learn that it was opened. Show Pictures gets those that stand in the text now;
  // an address that is written later waits for the button again (while it is typed it would be asked for letter by letter). They stay until the window is closed.
  const webHere = new Map(), webFailed = new Map(); let webBusy = false;
  function webAddress(src) {
    try { const u = new URL(src, "https://here.invalid/"); u.hash = ""; return /^https?:$/.test(u.protocol) && u.hostname !== "here.invalid" ? u.href : ""; } catch { return ""; }
  }
  // Puts what is here into the pictures of `root`, and takes the address from the others.
  function webPictures(root) {
    for (const i of root.querySelectorAll("img")) {
      const url = i.dataset.web || webAddress(i.getAttribute("src") || ""); if (!url) continue;
      if (i.parentElement?.localName === "picture") for (const s of i.parentElement.querySelectorAll("source")) s.remove();      // other addresses of the same picture
      i.removeAttribute("srcset");
      if (webHere.has(url)) { i.src = webHere.get(url); delete i.dataset.web; i.title = i.title === url ? "" : i.title; continue; }
      i.removeAttribute("src"); i.dataset.web = url; if (!i.alt) i.alt = "Picture"; if (!i.title) i.title = url;
    }
  }
  function webStrip() {
    const strip = $("#liveWeb"), urls = [...new Set($$("#live img[data-web]").map(i => i.dataset.web))], n = urls.length, lost = urls.filter(u => webFailed.has(u)), all = lost.length === n;
    strip.hidden = !n; if (!n) { strip.replaceChildren(); return; }
    const hosts = [...new Set(urls.map(u => new URL(u).host))], many = n > 1, from = hosts.slice(0, 2).join(", ") + (hosts.length > 2 ? ` and ${hosts.length - 2} more` : "");
    const says = all ? `${many ? n + " pictures" : "A picture"} from the web could not be shown: ${webFailed.get(lost[0])}` : `${many ? n + " pictures" : "A picture"} from the web ${many ? "are" : "is"} not shown (${from}).`;
    const go = el("button", { type: "button", className: "btn", disabled: webBusy, textContent: webBusy ? "Getting…" : all ? "Try Again" : many ? "Show Pictures" : "Show Picture" });
    go.addEventListener("click", () => showWeb(urls));
    strip.title = all ? lost.map(u => u + ": " + webFailed.get(u)).join("\n") : hosts.join("\n"); strip.replaceChildren(el("span", {}, says), go);
  }
  async function showWeb(urls) {
    if (webBusy) return;
    webBusy = true; webStrip();
    await Promise.all(urls.map(async u => { try { webHere.set(u, await api.webPicture(u)); webFailed.delete(u); } catch (e) { webFailed.set(u, e.message); } }));
    webBusy = false; webPictures($("#live")); webStrip(); S.lastHtml = $("#live").innerHTML; S.channel?.postMessage({ html: S.lastHtml });
  }
  let asked = 0, drawn = 0;                       // live views asked for, and the newest that is on the screen
  // The Inline Editing layout shares the live view's sanitised DOM and source ranges.
  function inlineBlocks(live, text) {
    const lines = linesOf(text), blocks = [];
    function add(node, range, kind) {
      if (!range) return;
      const [a, b] = range;
      if (a < 1 || b < a || b > lines.length || a <= (blocks.at(-1)?.b || 0)) return;
      blocks.push({a, b, node: copyOf(node), kind});
    }
    // Keep fragment targets out of the live view's ID space. Never parse the sanitised HTML again.
    function copyOf(node) {
      const copy = node.cloneNode(true);
      for (const el of [copy, ...copy.querySelectorAll("[id]")]) {
        if (el.id) el.dataset.inlineId = el.id;
        el.removeAttribute("id");
      }
      return copy;
    }
    const title = live.querySelector("#title-block-header");
    if (title && /^---\s*$/.test(lines[0])) {
      const end = lines.findIndex((line, i) => i && /^(---|\.\.\.)\s*$/.test(line));
      if (end > 0) add(title, [1, end + 1], "front");
    }
    for (const top of live.querySelectorAll("[data-pos]")) {
      if (top.closest("#title-block-header, .footnotes, #refs, #TOC") || top.parentElement.closest("[data-pos]")) continue;
      // Older Pandoc puts the range on a wrapper around a paragraph or list.
      const n = top.matches("div:not([class])") && top.children.length === 1 ? top.firstElementChild : top;
      if (n.matches("ul,ol")) {
        const items = [...n.children];
        items.forEach((item, i) => {
          const list = n.cloneNode(false);
          if (n.tagName === "OL") list.start = n.start + i;
          list.append(item.cloneNode(true));
          add(list, blockLines(item, lines), "list");
        });
        continue;
      }
      const kind = n.matches("h1,h2,h3,h4,h5,h6") ? n.localName :
        n.matches("pre,.sourceCode") || n.querySelector(":scope > pre") ? "pre" :
        n.matches("table") || n.querySelector("table") ? "table" :
        n.querySelector("math[display=block]") ? "math" : "p";
      add(n, blockLines(top, lines), kind);
    }
    for (const node of live.querySelectorAll(":scope > :is(.footnotes, #refs, #TOC)"))
      blocks.push({kind: "generated", node: copyOf(node)});
    return blocks;
  }

  async function renderLive(fromSave, force = false) {
    clearTimeout(S.renderTimer); S.renderTimer = 0;        // this one takes the place of one that waits
    const f = file(); if (!f) return;
    if (f.view) {
      const live = $("#live"); $("#liveWait").hidden = true; banner(""); live.replaceChildren(el("p", { className: "dim" }, "The live view shows a document. Open one, and it appears here.")); webStrip();
      liveBlocks = null; S.liveStatus = "none"; S.renderedFor = ""; S.lastHtml = live.innerHTML; if (S.channel) S.channel.postMessage({ html: S.lastHtml });
      return;
    }
    const text = S.editor.getText();
    if (kindOf(S.cur) !== "markdown") { S.liveStatus = "none"; renderOther(text); S.find?.liveFailed?.(); return; }
    const unchanged = text === f.original, path = S.cur, turn = ++asked;
    const late = () => S.cur !== path || turn < drawn;      // another file is in front meanwhile, or a newer text of this one was quicker
    S.liveStatus = "rendering"; S.find?.liveRendering?.();
    let html;
    try { html = await api.renderLive(f.outside ? "" : path, text, unchanged, force, !!f.outside); } catch (e) { if (!late()) { $("#liveWait").hidden = true; S.liveStatus = "failed"; banner("The live view could not render: " + e.message + " (it shows the last render)"); S.find?.liveFailed?.(); } return; }
    if (late()) return;
    drawn = turn; $("#liveWait").hidden = true;
    const live = $("#live"), top = $("#liveView").scrollTop;
    const another = S.renderedFor !== path;
    const made = harmless(html); placeTitle(made.content, text, path); webPictures(made.content);
    if (!f.outside) window.outsidePictures?.(made.content, text, path);
    if (S.channel) html = made.innerHTML;
    live.replaceChildren(made.content); webStrip(); $("#liveView").scrollTop = top; liveBlocks = null;
    const st = api.lastRender || {}, says = (st.warnings || []).map(w => w.replace(/^(WARN|NOTE)\s+/, ""));
    S.liveStatus = st.stopped || st.limit ? "stopped" : "ready";
    if (says.length) banner(says[0] + (says.length > 1 ? ` (and ${says.length - 1} more)` : ""), says.join("\n"));
    else banner(unchanged || st.live ? "" : `${st.kept} blocks are pandoc's own, ${st.rendered} edited block${st.rendered === 1 ? "" : "s"} from the stand-in renderer (the core renders those through pandoc too; math and citations show as typed here)`);
    S.renderedFor = S.cur; S.lastHtml = html;
    if (S.editor.setInline && S.layout === "inline" && text === S.editor.getText()) {
      const blocks = S.liveStatus === "ready" ? inlineBlocks(live, text) : [];
      document.body.classList.toggle("inline", blocks.length > 0);
      document.body.classList.toggle("inlineWhole", setting("inlineMarks") !== "cursor");
      S.editor.setInline(blocks);
    }
    if (S.channel) S.channel.postMessage({ html });
    if (S.liveStatus === "stopped") S.find?.liveFailed?.(); else S.find?.liveRendered?.();
    if (S.pendingJump?.path === path) { const id = S.pendingJump.id; S.pendingJump = null; jumpToId(id); }
    mirror(S.editor.selection());
    if (another) S.together?.followText();              // while one types the view stays where it is
  }
  // Pandoc makes the title over the document out of its first heading or its front matter and leaves out where it stood. A title that is found there word for
  // word gets its place, as every other block has one: for the search, a click, and going along with the text. Another one stays without.
  function placeTitle(content, text, path) {
    const node = content.querySelector("#title-block-header h1.title:not([data-pos])"), letters = s => s.replace(/[^\p{L}\p{N}]/gu, ""), wanted = node && letters(node.textContent);
    if (!wanted) return;
    const lines = linesOf(text), put = (from, to) => node.setAttribute("data-pos", `${path}@${from}:1-${to}:1`);
    let i = 0, fence = "";
    if (/^---\s*$/.test(lines[0])) for (i = 1; i < lines.length && !/^(---|\.\.\.)\s*$/.test(lines[i]); i++) if (/^title:/.test(lines[i]) && letters(lines[i].slice(6)) === wanted) return put(i + 1, i + 2);
    for (; i < lines.length; i++) {
      const mark = /^ {0,3}(`{3,}|~{3,})/.exec(lines[i]);
      if (mark) { if (!fence) fence = mark[1]; else if (mark[1].startsWith(fence)) fence = ""; continue; }
      if (fence) continue;
      const under = /^=+\s*$/.test(lines[i + 1] || "") && lines[i].trim(), head = under ? lines[i] : /^#\s+(.*)$/.exec(lines[i])?.[1];
      if (head) { if (letters(head.replace(/\s*\{[^{}]*\}\s*$/, "")) === wanted) put(i + 1, i + (under ? 3 : 2)); return; }
    }
  }
  let liveBlocks = null;                          // the blocks of the live view with their lines, worked out when they are first asked for
  const blocksNow = () => (liveBlocks = liveBlocks || $$("#live [data-pos]").map(node => ({ node, lines: blockLines(node) })).filter(b => b.lines));
  // The lines a block covers. Pandoc's end position of a list runs on to the start of the next block (past the blank line, a heading's line
  // included): so the end is cut at the next sibling's first line and the blank lines at its end are dropped.
  let split = { text: null, lines: [] };          // the lines of the text, worked out once per text: a long one has hundreds of blocks
  const linesOf = text => { if (split.text !== text) split = { text, lines: text.split("\n") }; return split.lines; };
  function blockLines(node, source) {
    const raw = node.getAttribute("data-pos") || "", at = raw.indexOf("@");
    if (at < 0) return null;
    let a = Infinity, c = 0, d = 1;
    for (const part of raw.slice(at + 1).split(";")) {
      const m = /^(\d+):\d+-(\d+):(\d+)$/.exec(part); if (!m) return null;
      const sa = +m[1], ec = +m[2], ed = +m[3];
      if (sa < a) a = sa;
      if (ec > c || (ec === c && ed > d)) { c = ec; d = ed; }
    }
    if (!Number.isFinite(a)) return null;
    let end = d === 1 && c > a ? c - 1 : c;
    const next = node.nextElementSibling && /@(\d+):/.exec(node.nextElementSibling.getAttribute("data-pos") || "");
    if (next) end = Math.min(end, +next[1] - 1);
    const lines = source || linesOf(S.editor.getText());
    while (end > a && !(lines[end - 1] || "").trim()) end--;
    return [a, end];
  }
  function onSelection(sel) {
    $("#stPos").textContent = sel.line + ":" + (AppCounts.count(S.editor.slice(sel.start, sel.at)).characters + 1);
    countSelection(); S.find?.selected();
    if (S.find?.ownsMirror?.()) return;
    S.together?.caretMoved(); mirror(sel);
  }
  // The blocks of the view that the selected lines belong to are marked.
  function mirror(sel) {
    if (S.find?.ownsMirror?.()) return;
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
  // Not while the view moves: block after block would pass under a pointer that rests, and the marks would hop through the text. When it stands again, what is under the pointer then is marked.
  let pointer = null, moving = 0;
  document.addEventListener("mouseover", e => { pointer = [e.clientX, e.clientY]; if (!moving) markUnder(e.target); });
  document.addEventListener("mousemove", e => { pointer = [e.clientX, e.clientY]; }, { passive: true });
  $("#liveView").addEventListener("scroll", () => {
    if (!moving) S.editor?.decorate([]);
    clearTimeout(moving);
    moving = setTimeout(() => { moving = 0; const at = pointer && document.elementFromPoint(...pointer); if (at) markUnder(at); }, num("mirrorRestMs"));
  }, { passive: true });
  function markUnder(at) {
    if (!flag("mirrorSource") || !S.editor || S.find?.ownsMirror?.()) return;
    const n = at.closest && at.closest("#live [data-pos]");
    if (!n) { S.editor.decorate([]); return; }
    const r = blockLines(n); if (!r) return;
    const starts = lineStarts(S.editor.getText()), end = i => (i < starts.length ? starts[i] - 1 : S.editor.getText().length);
    S.editor.decorate([{ from: starts[r[0] - 1], to: end(r[1]) }]);
  }
  document.addEventListener("mouseout", e => { if (!e.relatedTarget) { pointer = null; if (S.editor) S.editor.decorate([]); } });       // the pointer left the page, for the text beside it perhaps
  // a double click on a block puts the caret at its first line in the text
  document.addEventListener("dblclick", e => {
    const n = S.editor && e.target.closest && e.target.closest("#live [data-pos]"), r = n && blockLines(n);
    if (r) { S.editor.scrollTo(r[0]); S.editor.focus(); S.together?.rest(); }
  });

  // A link in the live view: a place on this page is scrolled to, a file of the project opens in its tab, a web address in another tab. Left alone, a browser would leave Colophon.
  function jumpToId(id) {
    if (id && document.body.classList.contains("inline")) {
      const target = $$("#editor .inl [data-inline-id]").find(n => n.dataset.inlineId === id);
      if (target) { target.scrollIntoView({block: "nearest"}); return; }
    }
    const n = id && document.getElementById(id);
    if (n && $("#live").contains(n)) {
      n.scrollIntoView();
      const r = blockLines(n);
      if (r && S.editor?.scrollTo) S.editor.scrollTo(r[0]);
    } else if (id) toast("Nothing here is called " + id);
  }
  function headingLine(text, id) {
    const want = id.toLowerCase();
    for (const h of AppOutline.headings(text)) {
      const explicit = /\{[^{}]*#([^\s{}]+)/.exec(h.title);
      if (explicit && explicit[1].toLowerCase() === want) return h.line;
      const slug = h.title.replace(/\s*\{[^{}]*\}\s*$/, "").toLowerCase().replace(/[^\p{L}\p{N}\s_-]/gu, "").trim().replace(/\s+/g, "-");
      if (slug === want) return h.line;
    }
    return 0;
  }
  async function openOutside(r) {
    const key = outsideKey(r.target), isView = r.kind === "image" || r.kind === "pdf", text = asText(r.text || "");
    const was = S.files[key];
    if (was?.pdf) was.pdf.close();
    S.files[key] = isView
      ? { outside: true, outsidePath: r.target, outsideName: r.name, outsideKind: r.kind, outsideUrl: r.id ? api.linkFileUrl(r.id) : null, view: r.kind, text: "", saved: "", original: "", sel: 0 }
      : opened({ outside: true, outsidePath: r.target, outsideName: r.name, outsideKind: r.kind, outsideUrl: null, text, saved: text, original: text, sel: 0 });
    const place = decoded(r.place || "");
    const line = !isView && place ? headingLine(text, place) : 0;
    S.pendingJump = !isView && r.kind === "markdown" && place ? { path: key, id: place } : null;
    await openFile(key, line || undefined);
    if (place && S.renderedFor === key) { S.pendingJump = null; jumpToId(place); }
  }
  async function followOutsideMdz(from, href, to) {
    const w = S.words.mdzLink;
    if (!to.allowed) {
      const said = await ask(fill(w.title, { file: S.mdz.file() }), [fill(w.body, { file: S.mdz.file() }), el("pre", { className: "cmd" }, to.target)], [["open", w.open]], true);
      if (said !== "open") return;
    }
    try {
      const r = await api.openLinkMdz(from, href, to.target);
      await openOutside(r);
    } catch (err) {
      toast(err.message || ("Could not open " + href), 5000);
    }
  }
  async function followLink(e) {
    const a = e.target.closest && e.target.closest("#live a[href], #editor .inl a[href]"); if (!a || e.defaultPrevented || e.button) return;
    const href = a.getAttribute("href");
    if (/^(https?:|\/\/)/i.test(href)) { a.target = "_blank"; a.rel = "noopener"; return; }          // the browser's own way, in a tab beside this one (the Mac app hands it to the browser)
    if (/^mailto:/i.test(href)) return;
    e.preventDefault();
    if (href.startsWith("#")) { jumpToId(decoded(href.slice(1))); return; }
    if (/^[a-z][a-z0-9+.-]*:/i.test(href)) { toast("This kind of link is not opened: " + href.split(":")[0] + ":"); return; }
    if (S.mdz) {                                                       // MDZip has a rule of its own, and the server knows it
      if (outsideTab()) { toast(S.words.mdzLink.fromOutside); return; }
      try {
        const to = await api.linkMdz(S.cur, href);
        if (to.path) {
          if (to.path === S.cur) jumpToId(decoded(to.place));
          else {
            const place = decoded(to.place || "");
            S.pendingJump = place ? { path: to.path, id: place } : null;
            await (S.editor.openFile || openFile)(to.path);
            if (place && S.renderedFor === to.path) { S.pendingJump = null; jumpToId(place); }
          }
        } else if (to.target) {
          await followOutsideMdz(S.cur, href, to);
        } else {
          toast(to.why);
        }
      } catch (err) { toast("Could not open " + href + ": " + err.message); }
      return;
    }
    // beside this file first, then from the top of the folder: pandoc reads the parts of a document from there
    const seen = base => { const u = new URL(href, "http://project/" + base.split("/").map(encodeURIComponent).join("/")); return { path: decoded(u.pathname.slice(1)), place: decoded(u.hash.slice(1)) }; };
    const places = [seen(S.cur), seen("")];
    const find = () => places.find(t => S.project.tree.some(n => n.name === t.path));
    try {
      if (!find()) S.project = await api.project();                    // another program may have made it since
      const to = find() || (S.project.treeTruncated != null ? places[1] : null);        // a list that was cut short proves nothing
      if (!to) toast("Not in this folder: " + places[1].path); else if (to.path === S.cur) jumpToId(to.place); else await (S.editor.openFile || openFile)(to.path);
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
    if (instead) ed.replaceRange(at, sel.to, e.put, e.selFrom, e.selTo); else ed.replaceRange(e.from, e.to, e.put, e.selFrom, e.selTo);
    S.last = null; ed.focus();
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
    if (!S.cur || file().view || file().outside) return;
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
  async function exportDialog(f) {
    const source = buildTarget(false), d = $("#dialog"); if (!source) { toast("Nothing to export: open a document (" + DOCUMENTS + ")"); return; }
    if (S.mdz && !await S.mdz.mayBuild()) return;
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
    if (!r.ok) { $("#stBuild").textContent = r.stopped ? "export stopped" : "export failed"; showLog(); outcome(r, r.stopped ? "The export was stopped." : output + " was not made."); if (!r.stopped && !resultShown()) toast(r.summary || output + " was not made.", 6000); return null; }
    const made = r.outputs || [], folder = made.length > 1 ? made[0].replace(/[^/]*$/, "") : "", what = folder ? folder + " (" + made.length + " pictures)" : made[0] || output;
    $("#stBuild").textContent = "exported " + what + " in " + r.seconds.toFixed(1) + " s"; toast("Exported " + what + (r.summary ? ". " + r.summary : ""));
    S.project = await api.project().catch(() => S.project); if (S.panel === "files") renderSide();
    return null;
  }
  // Save for Sharing (js/share.js): the main document's project as one file for other people. The native window has the system's panel and fetches the copy itself.
  // Save as .mdz: the same choice for a copy of one's own, with everything in it at first.
  async function shareCopy(whole = false) {
    if (whole && S.mdz) { toast("This is an .mdz already: Save writes " + S.mdz.file(), 4000); return; }
    if (S.project.unsaved) { toast("Save this text first: a copy is made of a project that has a place", 4000); return; }
    if (S.building) { toast("Wait until the build has ended", 4000); return; }
    if (S.cur && isDocument(S.cur)) await learnWhole(S.cur);
    const source = buildTarget(true), d = $("#dialog"); if (!source) { toast((whole ? "Nothing to pack" : "Nothing to share") + ": open a document (" + DOCUMENTS + ")"); return; }
    if (S.mdz && !await S.mdz.mayBuild()) return;
    const saveTexts = async () => { await saveMarks(); return await unsaved() || (S.tabs.some(unsavedMarks) ? "The marks in a PDF could not be saved" : ""); };
    const left = await saveTexts(); if (left) { toast(left, 4500); return; }
    if (d.open) return;
    let draw;
    const model = AppShare.start({ api: { ...api, share: choice => { S.exporting = true; busy(true); return api.share(choice); } }, file: source, whole, saveTexts, draw: () => draw(),
      ended: () => { busy(false); buildHint(); S.mdz?.refresh(); },             // the choices that are remembered are a file of the project
      deliver: r => { d.close(); deliverShared(r).catch(e => toast(e.message, 4500)); } });
    draw = AppShare.dialog(d, model, el);
    const closed = () => { if (d.open) return; d.removeEventListener("close", closed); model.close(); }; d.addEventListener("close", closed);
    model.ask(); d.showModal(); d.querySelector("[data-key=close]")?.focus();
  }
  async function deliverShared(r) {
    if (window.NATIVE) { window.NATIVE.post({ type: "shared", name: r.name }); return; }
    const url = await api.sharedUrl(); if (!url) { toast("The demo writes no file"); return; }
    const a = el("a", { href: url, download: r.name, hidden: true }); document.body.append(a); a.click(); a.remove();
    toast(r.name + " (" + AppShare.size(r.size) + ") is in your downloads", 4500);
  }
  const logLine = line => { const log = $("#log"); $("#logEmpty").hidden = true; log.append(el("div", { className: /^OK/.test(line) ? "ok" : "" }, line)); log.scrollTop = log.scrollHeight; };
  const showLog = () => { setView("log"); if (S.layout === "editor" || S.layout === "inline") setLayout("split"); };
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
    const left = anyDirty() ? await saveAll() : [];
    if (!left.length) return "";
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
  const viewingFile = () => !!file()?.view;
  const buildTarget = whole => viewingFile() || outsideTab() ? null : S.single ? (isDocument(S.cur) ? S.cur : null) : ((whole || !isDocument(S.cur)) && ((S.files[S.cur] || {}).whole || S.project.main)) || (isDocument(S.cur) ? S.cur : null);
  function buildHint() {
    const away = hiddenCommands(); $("#buildBtn").hidden = away.includes("file.build"); $("#buildMore").hidden = away.includes("file.export");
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
    if (viewingFile() && !S.building) return;
    if (S.building) { if (S.stoppable) { S.stoppable = false; $("#buildBtn").textContent = "Stopping…"; await api.stopBuild(); } return; }
    if (S.mdz && !await S.mdz.mayBuild()) return;
    busy(true); if (whole) await learnWhole(S.cur);                // from here a second press is no second build
    const target = buildTarget(whole); if (!target) { busy(false); toast("Nothing to build: open a document (" + DOCUMENTS + ")"); return; }
    const edits = S.edits, left = await unsaved(); if (left) { busy(false); toast("Not built: " + left); return; }
    S.stoppable = await api.stoppable();
    const log = $("#log"); log.textContent = ""; showLog(); $("#buildBtn").textContent = S.stoppable ? "Stop" : "Building…"; $("#stBuild").textContent = "building " + target + "…"; buildHint();
    const r = await api.build({ file: target, engine: S.engine }, logLine);
    busy(false); $("#buildBtn").textContent = "Build"; buildHint(); showEmpty();
    if (!r.ok) {
      $("#stBuild").textContent = r.stopped ? "build stopped" : r.failed ? "build failed" : "no build here yet";
      outcome(r, r.stopped ? "The build was stopped." : "The PDF was not built.");
      if (!r.stopped && !resultShown()) toast(r.summary || "The PDF was not built.", 6000);
      return;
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
    const make = [one && { label: "Build " + one, keys: keyLabel("file.build"), run: () => runBuild() }, all && all !== one && { label: "Build the whole document, " + all, keys: keyLabel("file.buildWhole"), run: () => runBuild(true) }, !S.single && one && isDocument(S.cur) && { label: titleOf("file.pinMain"), check: CHECKED["file.pinMain"](), run: () => pinMain() }].filter(Boolean);
    showAt($("#buildMore"), [...make, ...(make.length ? ["-"] : []), { head: "Engine" }, ...quick.map(([id, label]) => ({ label, check: now === id, run: choose(id, label) })),
      { label: "All engines (" + (engines.length - 1) + ")", sub: engines.filter(f => f.id !== "pdf").map(f => ({ label: f.menu.slice(1).concat(f.title).join(" › "), check: now === f.id.replace("pdf:", ""), run: choose(f.id.replace("pdf:", ""), f.title) })) }, ...always,
      "-", { label: titleOf("view.log"), keys: keyLabel("view.log"), run: COMMANDS["view.log"] }, ...(one ? [{ label: titleOf("file.export"), sub: exportTree() }] : [])]);
  }

  // ---------- side panels -------------------------------------------------------------------------------------------------------
  function setPanel(name) { S.panel = name; setSide(true); renderSide(); }
  // The side panel can be closed: the rail button of the open panel closes it, View, Side panel toggles it, and the choice is kept.
  function setSide(on) {
    S.sideOpen = on; document.body.dataset.side = on ? "on" : "off"; if (!S.single) api.store.set("side", on);
    $$("#rail button[data-panel]").forEach(b => { const now = on && b.dataset.panel === S.panel; b.classList.toggle("on", now); b.setAttribute("aria-pressed", String(now)); });
    $("#sideBtn").setAttribute("aria-pressed", String(on));
    reportState();
  }
  const searchable = n => !["bib", "pdf", "image", "other", "word", "external"].includes(n.kind);      // the files whose text the search reads
  async function renderSide() {
    const side = $("#side"); side.textContent = ""; side.classList.toggle("headed", S.panel === "settings");
    const panel = el("div", { className: "panel" }); side.append(panel);
    if (S.panel === "files") {
      panel.append(el("h3", {}, "Files"));
      fileTree(panel);
      if (treeNote(S.project)) panel.append(el("div", { className: "dim small", style: "padding:6px 12px" }, treeNote(S.project)));
      if (file()?.view === "convert") return;
      const outline = S.cur && !file()?.outside ? await api.outline(S.cur).catch(() => []) : [];      // a file that is gone has none
      const live = S.cur ? (file()?.outside ? (file().outsideKind === "markdown" ? headings(file().text) : []) : headings(file().text)) : outline;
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
      for (const n of d.files.sort((a, b) => byName(a.name, b.name))) {
        const item = row(n.name.split("/").pop(), fileIcon(n), n.name === S.cur, () => window.appOpen(n.name), n.name === S.project.main ? "main" : "", depth * 14);
        if (n.kind === "external" || S.files[n.name]?.view === "binary") item.classList.add("dim");
        panel.append(item);
        if (!S.single && n.kind === "markdown") pinButton(item, n.name);
        if (file()?.view === "convert" && AppConvert.choices(S.exports, n.name).length) AppConvert.draggable(item, n.name);
        item.addEventListener("contextmenu", e => rowMenu(e, n));
      }
    };
    walk(root, "", 0);
  }
  // At the end of a document's row: the pin of the main document, and one for another file under the pointer (its place is always kept free).
  // The menu of a file's row, by the right button. The browser's own menu (Back, Reload, Print) has nothing to say about a list of files.
  // Project names are relative. A tool tab can never shadow a project file.
  async function openDrop(input) {
    const entries = await input;
    const one = entries.length === 1 && entries[0];
    if (!one || one.path.includes("/") || S.project.unsaved || S.mdz ||
        !(/\.(pdf|txt|qmd|rst|typ|tex|org)$/i.test(one.path) || AppConvert.choices(S.exports, one.path).length))
      return convert("", null, entries);
    const w = S.words.front;
    if (!await ask(fill(w.copyHere, { file: one.path, folder: S.project.name }), w.copyWhy, [["copy", w.copy]], true)) return;
    const result = await api.takeOutside(one.file, one.path, "", true);
    S.project = await api.project();
    await window.appOpen(result.path);
  }
  const convertTab = "/Convert";
  window.appPdfTable = () => convert("", null, null, true);
  window.appConvertOutside = ids => convert("", ids);
  function conversionPanel(beside = null) {
    const labels = S.words.convert;
    const words = S.single ? { ...labels, ...labels.single } : labels;
    return AppConvert.panel({
      beside, foldAfter: () => num("pdfFoldAfter"), cropPixels: () => num("pdfCropPixels"),
      api, words, alone: S.alone, tree: () => S.project.tree, syntaxes: S.syntaxes, formats: S.exports, limit: () => num("convertMost"), cards: () => setting("convertLayout") === "cards",
      text: p => S.files[p] && !S.files[p].view && !S.files[p].outside ? S.files[p].text : null,
      open: p => opensFiles() && AppConvert.binary(p) ? openInItsApp(p) : window.appOpen(p),
      unsaved,
      async refresh() { S.project = await api.project().catch(() => S.project); renderSide(); },
      async build(request) {
        if (S.building) throw Error(words.busy);
        S.exporting = true; busy(true);
        try {
          const left = await unsaved(); if (left) throw Error(left);
          const result = await api.build(request, logLine);
          if (result.ok && request.keep !== false) { S.project = await api.project().catch(() => S.project); renderSide(); }
          return result;
        } finally { busy(false); buildHint(); }
      }
    });
  }
  async function convert(path = S.cur, ids = null, input = null, pdfTable = false) {
    if (S.mdz?.refuse()) return;
    const panel = S.files[convertTab]?.panel || conversionPanel();
    S.files[convertTab] = { view: "convert", panel, text: "", saved: "", original: "", sel: 0 };
    await openFile(convertTab);
    if (pdfTable) panel.pdfTable();
    else if (input) await panel.takeDrop(input);
    else if (ids) await panel.acceptOutside(ids);
    else panel.choose(S.files[path]?.outside ? "" : path, S.project.tree);
  }
  function rowMenu(e, n) {
    e.preventDefault(); e.stopPropagation();
    showMenu([{ label: "Open", run: () => window.appOpen(n.name) }, AppConvert.choices(S.exports, n.name).length && { label: titleOf("file.convert"), run: () => convert(n.name) }, !S.single && n.kind === "markdown" && { label: titleOf("file.pinMain"), check: !!S.project.mainPinned && n.name === S.project.main, run: () => pinMain(n.name) },
      ...(S.project.unsaved && S.project.tree.length < 2 ? [] : ["-", { label: S.words.files.delete, run: () => deleteFile(n.name).catch(e => toast(e.message, 5000)) }])].filter(Boolean), e.clientX, e.clientY);      // the only file of a text without a place is that text: closing the window drops it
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
    const row = el("div", { className: "field" + (s.kind === "flag" || s.kind === "number" ? " short" : "") }, label, input, help, err); row.dataset.key = s.key;
    if (s.key === "wordCacheMiB" && api.wordClear) {
      row.append(el("button", { type: "button", className: "btn", textContent: "Clear Word previews",
        onclick: () => api.wordClear().then(() => toast("Word previews cleared.")).catch(e => toast(e.message)) }));
    }
    return row;
  }
  // One role of the colouring: its colour while the window's system is light and while it is dark, and the way back to the theme's.
  function colourRow(s) {
    const role = s.key.slice(6), row = el("div", { className: "field wells" }, el("label", { title: s.key }, AppSettings.label(s))), now = dark => { if (S.fileIcons.colours[role]) return AppFileIcons.colours(S.fileIcons, role, setting)[+dark]; const c = AppColours.resolve(S.syntaxes, api.themes, setting, dark); return (role === "lineNumbers" ? c.numbers : c.roles[role]) || c.text || (dark ? "#e6e6e8" : "#1d1d1f"); };
    const wells = [false, true].map(dark => AppColour.well({
      value: now(dark), title: AppSettings.label(s) + (dark ? ", dark" : ", light"),
      store: api.store, words: S.words
    }));
    const back = el("button", { className: "link", textContent: "Reset", title: "Back to the theme's colour", onclick: () => { api.clearSetting(s.key); S.settings[s.key] = ""; applySetting(s.key); wells.forEach((w, i) => { w.setColour(now(!!i)); }); back.style.visibility = "hidden"; } });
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
      const own = { ...S.own }; if (text === undefined || (text !== "none" && AppKeys.parse(text) === AppKeys.keyOf(defaults()[id], MAC))) delete own[id]; else own[id] = text;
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
    if (key === "wordCacheMiB" && api.wordLimit) api.wordLimit(num(key)).catch(e => toast(e.message));
    if (key === "editorKind") switchEditorKind(setting("editorKind"));
    if (key === "diskCheckMs") scheduleDiskCheck();
    if (key === "tabWidth" || key === "tabSpaces" || key === "wrapIndent") setIndent();
    if (key === "fontSize") sizeText();
    if (/^(mark(Brackets|SameWords)|pairMarkOpacity|bracketScanChars)$/.test(key)) setPairs();
    if (key === "textInset" || key === "lineNumberSeparator") spaceText();
    if (key === "autosaveDelayMs") saveSoon();
    if (key === "scrollTogether") { S.together?.followText(); reportState(); }
    if (key === "mirrorSource") { S.editor.decorate([]); mirror(S.editor.selection()); reportState(); }
    if (key === "tabNameMin") renderTabs();
    if (key === "fileIcons" && S.panel === "files") renderSide();
    if (key === "mainDocument") api.project().then(p => { S.project = p; showMain(); }, () => {});
    if (key === "outsideMarkOpacity" || key === "outsideCardLines") markLook();
    if (key === "inlineMarks" && S.layout === "inline") {
      document.body.classList.toggle("inlineWhole", setting(key) !== "cursor");
      S.editor.refreshInline();
    }
    if (key === "renderMode") { banner(""); if (setting(key) !== "manual") renderLive(); }
    if (key === "focusLeaveButton") document.body.dataset.focusButton = flag("focusLeaveButton") ? "on" : "off";
    if (key === "renderAutoMaxLines" || key === "renderDelayMs") toast(key + " = " + setting(key));
  }
  // ---------- chrome: menus, layouts, views, splitters ---------------------------------------------------------------------------
  // ---------- History (js/history.js): it lies over the window, which can do nothing meanwhile -------------------------------------
  function historyNote(note) {                 // the line over the text after a version was restored: {when, path, was, after}; it goes with the next change of the text and with another file
    const box = $("#historyNote"); box.hidden = !note; box.replaceChildren(); S.restored = note; if (!note) return;
    const says = el("span", {}, S.words.history.restored.replace("{{when}}", () => note.when)); says.setAttribute("role", "status");
    const undo = () => { const there = noteHolds(); historyNote(null); if (there) undoTo(note.was); };
    box.append(says, ...[["undo", undo], ["open", () => S.history.open()]].map(([word, run]) => el("button", { type: "button", className: "btn", textContent: S.words.history[word], onclick: run })));
  }
  const noteHolds = () => S.cur === S.restored.path && !file()?.view && S.editor.getText() === S.restored.after;
  // A file came in front, or its text changed: the line over the text and an open History view hold only for the one they were made for.
  function historyFollows() { if (S.restored && !noteHolds()) historyNote(null); if (S.history?.isOpen() && S.history.state().path !== S.cur) S.history.close(); }
  function undoTo(was) {                       // the editor's own step back; where it has none (a plain box after a change without the focus), the text is put back
    S.editor.undo(); const now = S.editor.getText(); if (now !== was) S.editor.change([{ from: 0, to: now.length, insert: was }]);
  }
  function startHistory() {
    const behind = ["#topbar", "#sidebar", "#splitSide", "#work", "#status", "#find", "#leaveFocus"];
    const through = run => { behind.forEach(s => ($(s).inert = false)); try { run(); } finally { if (view.isOpen()) behind.forEach(s => ($(s).inert = true)); } };      // an editor that takes no focus keeps no Undo
    const view = AppHistory.start({ box: $("#history"), api, words: () => S.words.history, path: () => (file() && !file().view && !file().outside ? S.cur : null), now: () => S.editor.getText(), locked: () => !!S.mdz?.readOnly() || outsideTab(),
      apply: edits => through(() => S.editor.change(edits)), undo: was => through(() => undoTo(was)), headings: AppOutline.headings, menu: showAt, toast, note: historyNote,
      left: () => { behind.forEach(s => ($(s).inert = false)); document.body.classList.remove("in-history"); S.editor.focus(); },
      copy: async text => { const [, stem, end] = /^(.*?)(\.[^./]*)?$/.exec(S.cur); let n = 2; while (S.project.tree.some(t => t.name === stem + "-" + n + (end || ""))) n++;
        const name = stem + "-" + n + (end || ""); await api.createFile(name, text); S.project = await api.project(); await openFile(name); } });
    S.history = { ...view, open: () => {
      if (view.isOpen()) return view.close(); if (!file() || file().view || file().outside) { toast(file()?.outside ? S.words.mdzLink.readOnly : S.words.history.noText); return; }
      if (S.project.unsaved) { toast(S.words.history.unsaved, 5000); return; }
      if (S.find?.isOpen()) S.find.close(); historyNote(null); behind.forEach(s => ($(s).inert = true)); document.body.classList.add("in-history"); return view.open(); } };
  }
  function setLayout(l) {
    if (l === "tab" && window.NATIVE) return;
    if (l === "tab") { window.open(location.pathname + "#preview", "app-preview"); toast("Preview opened in a browser tab; it follows this page"); return; }
    if (l === "focus" && S.layout !== "focus" && flag("focusHint")) toast("Focus mode: press Esc to leave it", 4500);
    if (l === "inline" && !S.editor?.setInline) l = "editor";
    const entering = l === "inline" && S.layout !== l;
    if (S.editor?.setInline && S.layout === "inline" && l !== "inline") {
      document.body.classList.remove("inline");
      S.editor.setInline([]);
      document.body.classList.remove("inlineWhole");
    }
    S.layout = l; document.body.dataset.layout = l; $("#resultBtn").setAttribute("aria-pressed", String(resultShown())); api.store.set("layout", l); reportState(); S.together?.followText(); S.find?.layoutChanged?.();
    if (entering && S.cur) renderLive();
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
  let besidePanel;
  const conversions = new WeakMap();
  function followConversion() {
    const button = $("#viewSeg [data-view=convert]"), current = file();
    const eligible = current && !current.view && !current.outside && window.AppConvert && S.exports && isDocument(S.cur) && AppConvert.choices(S.exports, S.cur).length;
    button.hidden = !eligible;
    if (besidePanel && (besidePanel.owner !== current || S.view !== "convert" || !eligible)) {
      besidePanel.dispose();
      besidePanel = null;
    }
    if (S.view !== "convert") return;
    if (!eligible) { setView("html"); return; }
    if (besidePanel) { besidePanel.changed(); return; }
    if (!conversions.has(current)) conversions.set(current, {});
    const source = S.cur;
    besidePanel = conversionPanel({
      source, state: conversions.get(current), pdf: () => runBuild(),
      text: () => file() === current ? S.editor.getText() : current.text,
      occupied: path => S.files[path] && !S.files[path].view && isDirty(S.files[path])
    });
    besidePanel.owner = current;
    besidePanel.id = "convertView";
    $("#previewBody").append(besidePanel);
    besidePanel.choose(source, S.project.tree);
  }
  function setView(v) { S.view = v; followConversion(); if (S.view !== v) return; document.body.classList.toggle("first-view", v === "html"); $("#viewSeg [data-view=log]").hidden = v !== "log" && !$("#log").textContent; showEmpty(); $$("#viewSeg button").forEach(b => b.classList.toggle("on", b.dataset.view === v)); $("#liveView").hidden = v !== "html"; $("#pdfView").hidden = v !== "pdf"; $("#logView").hidden = v !== "log"; showPdf(); S.together?.followText(); S.find?.layoutChanged?.(); }
  // A menu of commands.json, with the commands that this page has and can do where it runs. What the Mac keeps in the Colophon menu stands at the end
  // of another one here (`noAppMenu`).
  function menuItems(id) {
    const moved = Object.keys(S.commands.noAppMenu).filter(c => S.commands.noAppMenu[c] === id), menu = S.commands.menus.find(m => m.id === id);
    const items = [...menu.items, "-", ...moved].filter(c => c === "-" || ((c in COMMANDS || c === "file.export") && !(ABSENT[c] && ABSENT[c]())));
    return items.filter((c, i) => c !== "-" || (i > 0 && items[i - 1] !== "-" && items.slice(i).some(o => o !== "-"))).map(c => (c === "-" ? c
      : c === "file.export" ? { label: titleOf(c), sub: exportTree() }
      : { label: titleOf(c), keys: c === "file.openFolder" && !editableFolder() ? window.__colophonHost.openFolderLabel : keyLabel(c), check: !!(CHECKED[c] && CHECKED[c]()), run: COMMANDS[c] }));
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

  function refreshAll() { followConversion(); wordPanel?.notice(); const f = file(); document.body.classList.toggle("viewing", viewingFile()); document.body.classList.toggle("converting", f?.view === "convert"); buildHint(); document.body.dataset.file = S.cur ? "on" : "off"; showProjectStart(); document.title = (S.single && S.cur && S.cur !== convertTab ? S.cur : S.project.name) + " \u2013 Colophon"; $("#stKind").textContent = S.cur ? (f?.outside ? (f.outsideKind === "markdown" ? "Markdown" : f.outsideKind === "pdf" ? "PDF" : f.outsideKind === "image" ? "picture" : "text") : S.cur.endsWith(".md") ? "Markdown" : S.cur.endsWith(".bib") ? "BibTeX" : f?.view === "pdf" ? "PDF" : f?.view === "word" ? S.words.front.word : "text") : ""; if (f) { if (f.view) { clearTimeout(S.countTimer); clearTimeout(S.selectTimer); showCounts(); } else countText(); renderLive(); } }

  // ---------- the native window (WKWebView): it owns the shortcuts and the menu bar and calls these; the page tells it what to show -----------
  function turn(key) { S.settings[key] = flag(key) ? "0" : "1"; api.setSetting(key, S.settings[key]); applySetting(key); }
  // Everything the page does, by its name in commands.json.
  const COMMANDS = {
    "help.keys": () => window.showKeyHelp($("#dialog"), el, S.commands, keyLabel, titleOf, S.words.keyHelp),
    "file.convert": () => convert().catch(e => toast(e.message)),
    "app.about": about, "app.settings": () => setPanel("settings"),
    "file.openFolder": () => window.NATIVE.post({ type: "command", command: "openFolder" }), "file.open": () => window.NATIVE.post({ type: "command", command: "openFile" }), "file.newTab": () => newFile().catch(e => toast(e.message)),
    "file.closeTab": () => (S.tabs.length < 2 && ownWindow() ? COMMANDS["file.closeWindow"]() : S.cur && closeTab(S.cur)),      // the last tab takes the window with it, which asks as it does by its red button
    "file.closeWindow": () => window.NATIVE.post({ type: "command", command: "closeWindow" }), "file.save": save, "file.history": () => S.history.open(), "file.share": () => shareCopy().catch(e => toast(e.message, 4500)), "file.pack": () => shareCopy(true).catch(e => toast(e.message, 4500)), "file.build": () => runBuild(), "file.buildWhole": () => runBuild(true), "file.pinMain": () => pinMain(), "file.print": () => printPdf().catch(e => toast(e.message, 4500)),
    "edit.undo": () => S.deleted.length || undoing ? undoDelete() : (pdfHere() || S.editor).undo(), "edit.redo": () => (pdfHere() || S.editor).redo(), "edit.goToLine": () => (pdfHere() ? pdfHere().askPage() : goToLine()), "edit.findAll": () => setPanel("search"),
    "edit.find": () => (pdfHere() ? pdfHere().find() : S.find.open()), "edit.replace": () => (pdfHere() ? pdfHere().find() : S.find.open(true)), "edit.findNext": () => (pdfHere() ? pdfHere().next(1) : S.find.go(1)), "edit.findPrevious": () => (pdfHere() ? pdfHere().next(-1) : S.find.go(-1)),
    "edit.findSelection": () => (pdfHere() ? pdfHere().find(String(getSelection())) : S.find.useSelection()),
    "edit.nextChange": () => withOutside(o => o.next()), "edit.keepChanges": () => withOutside(o => o.keepAll()), "edit.putBackChanges": () => withOutside(o => o.putAllBack()),
    "view.inline": () => setLayout("inline"),
    "view.split": () => setLayout("split"), "view.editorOnly": () => setLayout("editor"), "view.previewOnly": () => setLayout("preview"),
    "view.preview": () => setLayout(resultShown() ? "editor" : "split"), "view.log": () => { if (!resultShown()) setLayout("split"); setView("log"); },
    "edit.symbol": () => symbolsPicker([$("#insertBtn"), $("#menus [data-menu=insert]"), $("#menuBtn")].find(b => b.offsetParent) || $("#topbar")),
    "view.previewTab": () => setLayout("tab"), "view.focus": () => setLayout("focus"), "view.scrollTogether": () => turn("scrollTogether"), "view.markSource": () => turn("mirrorSource"),
    "view.zoomIn": () => (pdfHere() ? pdfHere().zoom(1) : sizeText(S.larger + num("fontSizeStep"))), "view.zoomOut": () => (pdfHere() ? pdfHere().zoom(-1) : sizeText(S.larger - num("fontSizeStep"))), "view.actualSize": () => (pdfHere() ? pdfHere().zoom(0) : sizeText(0)),
    "view.sidePanel": () => setSide(!S.sideOpen), "view.files": () => setPanel("files"),
    "view.reload": reload, "view.codeMirror": () => switchEditorKind("codemirror"), "view.plainBox": () => switchEditorKind("plain"),
    "window.nextTab": () => cycleTab(1), "window.previousTab": () => cycleTab(-1),
  };
  // An .mdz that is open to read only: what would change something says so instead.
  const CHANGES = /^(file\.newTab|edit\.(undo|redo|replace|symbol|keepChanges|putBackChanges))$/, EDITS = /^edit\.(undo|redo|replace|symbol|keepChanges|putBackChanges)$/, unlessLocked = (run, id) => () => (S.mdz?.refuse() || (EDITS.test(id) && refuseOutside()) ? undefined : run());
  for (const id in COMMANDS) if (CHANGES.test(id)) COMMANDS[id] = unlessLocked(COMMANDS[id], id);
  // Insert and Format: every command of the table that puts something into the text.
  const puts = id => { const c = S.commands.commands[id]; return !!c && (c.text || c.lines || c.shift || c.heading) !== undefined; };
  const zooms = id => /^view\.(zoomIn|zoomOut|actualSize)$/.test(id);
  function takeCommands(table) { S.commands = table; for (const id in table.commands) if (puts(id)) COMMANDS[id] = () => { const by = table.commands[id].shift; if (by && pdfHere()) pdfHere().travel(by); else if (S.cur && !file().view && !S.mdz?.refuse() && !refuseOutside()) (S.asks[id] || insert)(id); }; }
  // which rows carry a tick, and which are not there where the page runs
  const layoutIs = l => () => S.layout === l, panelIs = p => () => !!S.sideOpen && S.panel === p;
  const CHECKED = {
    "view.inline": layoutIs("inline"),
    "view.split": layoutIs("split"), "view.editorOnly": layoutIs("editor"), "view.previewOnly": layoutIs("preview"), "view.focus": layoutIs("focus"),
    "file.pinMain": () => !!S.project.mainPinned && S.cur === S.project.main, "view.sidePanel": () => S.sideOpen, "view.preview": resultShown, "view.files": panelIs("files"),
    "view.scrollTogether": () => flag("scrollTogether"), "view.markSource": () => flag("mirrorSource"), "view.codeMirror": () => S.editor.kind === "codemirror", "view.plainBox": () => S.editor.kind === "textarea",
  };
  const ownWindow = () => !!window.NATIVE && (!window.__colophonHost || !!window.__colophonHost.closeWindow);       // a window that closes when the page asks for it: the Mac's, and a shell that says so
  const documentCommands = ["file.build", "file.buildWhole", "file.export", "file.pinMain", "file.pack", "file.share"];
  const folderCommands = ["file.pack", "file.share", "file.pinMain", "file.buildWhole"];
  // A build under way keeps its button, whatever file is in front: it is the only way to stop it.
  // One file and no project: only when whoever opened the page says so (`single=1`). `open` alone names the file to begin with, as the Mac's window does for a project.
  const launchedSingle = (launch, project) => !!launch && !!launch.get("open") && launch.get("single") === "1" && !project.unsaved && !project.mdz;
  const hiddenCommands = () => (viewingFile() || outsideTab() || (S.single && !isDocument(S.cur)) ? documentCommands : S.single ? folderCommands : []).filter(id => id !== "file.build" || !S.building)
    .concat(S.editor?.setInline ? [] : ["view.inline"]);
  const ABSENT = {
    ...Object.fromEntries(documentCommands.map(id => [id, () => hiddenCommands().includes(id)])),
    "view.inline": () => !S.editor?.setInline,
    "file.closeWindow": () => !ownWindow(), "file.history": () => !file() || !!file().view || outsideTab(), "file.open": () => !window.__colophonHost?.openFile, "file.openFolder": () => !(window.NATIVE && window.__colophonHost && window.__colophonHost.openFolder), "view.previewTab": () => !!window.NATIVE };
  // What a native window asks for by an older name, or has no row in a menu.
  const NAMES = { save: "file.save", render: "view.reload", reload: "view.reload", build: "file.build", buildWhole: "file.buildWhole", newTab: "file.newTab", closeTab: "file.closeTab",
    undo: "edit.undo", redo: "edit.redo", settings: "app.settings", layoutSplit: "view.split", layoutEditor: "view.editorOnly", layoutPreview: "view.previewOnly",
    layoutFocus: "view.focus", nextTab: "window.nextTab", previousTab: "window.previousTab", toggleSide: "view.sidePanel" };
  // key -> command. Undo and Redo are the editor's own keys, the folder's key is the Windows shell's (a setting of it), and the Mac's window has its own
  // Settings and About.
  const ownKey = id => !((/^edit\.(undo|redo)$/.test(id) || (id === "file.openFolder" && !editableFolder())) || (/^app\./.test(id) && window.NATIVE && !window.__colophonHost) || (ABSENT[id] && ABSENT[id]()));
  const pageKeys = () => new Map(Object.keys(COMMANDS).filter(id => keyOf(id) && ownKey(id)).map(id => [keyOf(id), id]));
  // The number keys of the Windows window (`winNumbers` in the table): 1 to 8 is that tab, 9 the last one.
  const tabOf = key => {
    const n = window.__colophonHost && /[1-9]$/.test(key) && key.slice(-1);
    return n && AppKeys.parse(S.commands.commands["window.tabs"].winNumbers + "+" + n) === key ? (n === "9" ? "tabLast" : "tab" + n) : undefined;
  };
  function onKey(e) {
    if (document.body.inert || e.target.closest?.(".cvPicker, .cvDialog")) return;
    if (S.waiting) { e.preventDefault(); e.stopPropagation(); S.waiting(e); return; }          // a new shortcut is being pressed (settings)
    if (pops.length && menuKey(e)) { e.preventDefault(); e.stopPropagation(); return; }
    if (S.history?.isOpen()) {                        // the keys are its own; the window's commands wait, but for its own one, closing the window and Undo
      const id = S.keys.get(AppKeys.pressed(e)), typed = e.target.closest?.("input");
      if (S.history.key(e) || (id && !typed)) { e.preventDefault(); e.stopPropagation(); }
      if (id === "file.history" || id === "file.closeWindow") COMMANDS[id](); else if (AppKeys.pressed(e) === keyOf("edit.undo") && !typed) { e.preventDefault(); S.history.undo(); }
      return;
    }
    if (e.key === "Escape" && S.layout === "focus") {
      if (S.find?.isOpen()) { e.preventDefault(); e.stopPropagation(); S.find.close(); return; }
      setLayout("split");
    }
    const key = AppKeys.pressed(e), id = S.keys.get(key) || tabOf(key) || (/[=+]$/.test(key) && S.keys.get(key.replace("shift+", "").replace(/\+$/, "=")));      // the + of Zoom In is the = key with Shift, or a key of its own
    if (key === keyOf("edit.undo")) {
      if (!e.repeat) undoHeld = false;
      if (!id && (S.deleted.length || undoing || undoHeld) && (e.target.closest?.("#editor") || !e.target.closest?.("input, textarea, dialog"))) {
        e.preventDefault(); e.stopPropagation(); if (!undoHeld) undoDelete(); undoHeld = true; return;        // a key that is held down brings back one file
      }
    }
    if (!id && pdfHere() && key === keyOf("edit.undo") && !e.target.closest?.("input, textarea")) { e.preventDefault(); e.stopPropagation(); COMMANDS["edit.undo"](); return; }      // no editor has it here
    if (!id || ((puts(id) || zooms(id)) && !(e.target.closest && (e.target.closest("#editor") || ((zooms(id) || S.commands.commands[id].shift) && pdfHere() && !e.target.closest("input, textarea")))))) return;      // a template goes into the text, not into a search field; outside of the text the zoom is the browser's
    e.preventDefault(); e.stopPropagation();                                                 // before the editor's own binding (Mod-i selects the parent syntax)
    if (!e.repeat || zooms(id)) COMMANDS[id]();                                                         // a key that is held down is pressed once (a second Build would be Stop)
  }
  // A question with its answers as buttons ([word, label], the first is the usual one); "" when it is closed without one.
  // `careful`: Return is Cancel, so that nothing happens by a key pressed too early.
  const ask = (title, text, answers, careful = false) => new Promise(done => {
    const d = $("#dialog"); let said = ""; d.textContent = "";
    d.append(el("h2", {}, title), el("div", { className: "dim" }, text), el("div", { className: "buttons" }, el("button", { className: "btn", textContent: "Cancel", onclick: () => d.close() }),
      ...answers.map(([word, label], i) => el("button", { className: i ? "btn" : "btn primary", textContent: label, onclick: () => { said = word; d.close(); } })).reverse()));
    const closed = () => { if (d.open) return; d.removeEventListener("close", closed); done(said); };       // while it is open: the event of the dialog before it, which comes late
    d.addEventListener("close", closed); d.showModal(); d.querySelector(careful ? ".buttons .btn" : ".primary").focus();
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
    const url = S.files[path]?.outside ? S.files[path].outsideUrl : await api.rawUrl(path); if (!url) { toast("The demo has no PDF to print"); return; }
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
  window.appOpen = async path => { S.history?.close(); try { await openFile(path); return true; } catch (e) { toast("Could not open " + path + ": " + (e.message || e)); return false; } };
  // The cross of a tab (true = it is closed), and a tab put in another place, counted from 0 among the others.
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
  window.appDirty = () => homeless() || !!S.mdz?.dirty() || anyDirty() || S.tabs.some(p => S.files[p]?.lost || outsideOf(p).both || unsavedMarks(p));
  const saveMarks = () => Promise.all(S.tabs.filter(unsavedMarks).map(p => S.files[p].pdf.save()));
  // The native windows call this before they close or quit: what the pause in the typing would save is saved now. true = something is left that only the person can settle.
  window.appSettle = async () => {
    while (S.tabs.some(p => S.files[p]?.saving)) await new Promise(r => setTimeout(r, 20));
    await Promise.all([autosave(), num("autosaveDelayMs") > 0 ? saveMarks() : null]); await S.mdz?.refresh();
    return window.appDirty();
  };
  // The native window that closes for good: the .mdz's folder is taken away. `discard`: also with changes that are not in the file. {closed, kept?} or {error}
  window.appCloseArchive = async discard => {
    if (!S.mdz) return { closed: true };
    document.body.inert = true;                                    // what is typed from here on would be in no file
    try {
      if (!discard && window.appDirty()) throw Object.assign(new Error(`${S.mdz.file()} has changes that are not saved`), { code: "changed" });
      return await S.mdz.close(!!discard);
    } catch (e) { document.body.inert = false; return { error: e.message, code: e.code || "" }; }
  };
  window.addEventListener("beforeunload", e => { if (!window.NATIVE && S.project && window.appDirty()) e.preventDefault(); });      // the native windows ask by themselves
  // A replacement server has another origin. Transfer open buffers and the exact versions they
  // were opened against, so an external edit during the restart still produces a conflict.
  window.appCheckpoint = () => {
    if (file() && !file().view && !file().outside) {
      file().text = S.editor.getText();
      file().sel = S.editor.selection().from;
    }
    document.body.inert = true;
    const kept = S.tabs.filter(p => !S.files[p]?.outside);
    return { cur: kept.includes(S.cur) ? S.cur : kept[0] || null, tabs: kept.map(p => [p, S.files[p], api.fileVersion(p), S.editor.outside?.marks(p) || []]) };
  };
  window.appResume = () => { document.body.inert = false; };
  window.appRestoreTabs = async checkpoint => {
    S.deleted = [];                               // another server, which kept nothing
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
  // The files that were not written. What was typed while they were being written is newer than the save, and no failure of it.
  async function saveAll() {
    const failed = [];
    for (const p of [...S.tabs]) {
      const f = S.files[p]; if (!f || f.view || f.outside) continue;
      const text = p === S.cur ? (f.text = S.editor.getText()) : f.text;
      if (text === f.saved) continue;
      if (!await writeTab(p, f, text)) failed.push(p);
    }
    renderTabs(); return failed;
  }
  window.appSaveForBuild = async () => { await saveAll(); return anyDirty(); };       // a build takes the texts as they stand, also where lines wait for a choice
  window.appSaveAll = async () => {
    await saveAll(); await saveMarks();
    const waiting = S.tabs.find(p => S.files[p]?.lost || outsideOf(p).both), lost = S.files[waiting]?.lost;
    if (waiting) { if (waiting !== S.cur) await openFile(waiting); toast(lost ? waiting + LOST[lost] + "." + ONLY_HERE : "Choose between your lines and the other program's in " + waiting + " first", 4500); }
    else if (S.mdz && (S.mdz.dirty() || !S.mdz.readOnly()) && !S.mdz.refuse()) await S.mdz.save();      // one open to read only may have been changed by another program: the page says why it is not written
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
    historyFollows(); countText();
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
  // A newer version has a page at GitHub: a line in the status bar that leads there, until the person hides it for that version.
  async function tellUpdate() {
    if (!flag("tellUpdates")) return;
    const found = await api.update(); if (!found.version) return;
    const seen = "update-" + found.version.replace(/\./g, "-"), w = S.words.update;
    if ((await api.hints().catch(() => ({ seen: [] }))).includes?.(seen)) return;
    const box = $("#stUpdate"), hide = el("button", { type: "button", title: w.hide, onclick: () => { box.hidden = true; api.seeHint(seen).catch(() => {}); } }, icon("close"));
    hide.setAttribute("aria-label", w.hide);
    box.replaceChildren(el("a", { href: found.page, target: "_blank", rel: "noopener", title: w.tip }, fill(w.newer, { version: found.version })), hide); box.hidden = false;
  }
  window.appTellUpdate = tellUpdate;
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
    const f = file(), box = $("#outsideNotice"), n = f && !f.view && !f.outside ? outsideOf(S.cur) : { taken: 0, both: 0 }, all = n.taken + n.both, name = S.cur;
    const count = $("#stOutside"); count.hidden = !all; count.textContent = all === 1 ? "1 change from outside" : all + " changes from outside";
    let says = "", buttons = [];
    if (f?.outside) { says = fill(S.words.mdzLink.banner, { file: S.mdz?.file() || ".mdz", path: f.outsidePath }); }
    else if (f?.conflict) { says = `You and another program changed the same lines of ${name}.`; buttons = [["Keep Mine", () => resolveConflict(false)], ["Load from Disk", () => resolveConflict(true)]]; }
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
        if (f && !f.view && !f.outside && !f.saving && await checkFileDisk(p, f)) changed = true;
      }
      await S.mdz?.refresh();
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
  window.appCommand = name => {
    const id = NAMES[name] || name, c = COMMANDS[id]; if (!c || hiddenCommands().includes(id)) return false;
    if (S.history?.isOpen()) { if (id === "edit.undo") { S.history.undo(); return true; } if (!/^(file\.(history|closeWindow)|app\.)/.test(id)) S.history.close(); }      // a menu outside the page: the view gives way first
    c(); return true;
  };
  window.appHas = name => (NAMES[name] || name) in COMMANDS && !hiddenCommands().includes(NAMES[name] || name);
  function anyDirty() { return S.tabs.some(p => { const f = S.files[p]; return f && !f.view && !f.outside && (p === S.cur ? S.editor.getText() !== f.saved : isDirty(f)); }); }
  function nativeState() { return { type: "state", hiddenCommands: hiddenCommands(), project: S.project.name, main: S.project.main, cur: S.cur, tabs: S.tabs.length, dirty: window.appDirty(), building: !!S.building, archive: S.mdz?.file() || null, checked: Object.keys(CHECKED).filter(id => CHECKED[id]()) }; }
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
  $("#tabs").addEventListener("pointerdown", dragTab);
  // The middle button closes a tab. Its press would start the browser's own scrolling, its click would paste on Linux. A press of the left one leaves the keyboard with the text.
  $("#tabs").addEventListener("mousedown", e => { if (e.button > 1) return; e.preventDefault(); if (!e.button) return; const tab = e.target.closest(".tab"); if (!tab) return;
    window.addEventListener("mouseup", up => { if (up.button === 1 && up.target.closest?.(".tab") === tab) closeTab(tab.dataset.path); }, { once: true }); });
  $("#tabs").addEventListener("auxclick", e => { if (e.button === 1) e.preventDefault(); });
  $("#tabs").addEventListener("wheel", e => { if (!e.deltaX && e.deltaY && !e.ctrlKey) { e.currentTarget.scrollLeft += e.deltaY; e.preventDefault(); } }, { passive: false });
  window.appSay = (message, stays) => toast(message, stays ? 2 ** 31 - 1 : 6000);        // what the window has to say: its title bar shows no words
  function reportState() {
    if (!window.NATIVE || !S.project) return;
    const st = JSON.stringify(nativeState());
    if (st !== reportState.last) { reportState.last = st; window.NATIVE.post(JSON.parse(st)); }
  }

  function tips() { $$("[data-tip]").forEach(b => { const id = b.dataset.tip; b.title = (S.single && b.id === "sideBtn" ? S.words.front.folder : titleOf(id)) + (keyLabel(id) ? " (" + keyLabel(id) + ")" : ""); }); }

  // ---------- the result beside a native text (`#result`) -----------------------------------------------------------------------
  // A native window (the Mac's editor) shows this page in its result pane: the live view alone. The text is in the window, so the window hands over the text, the selection and the
  // first line on the screen (`appResult`), and the page tells it which lines are under the pointer, which line was double-clicked and which file a link names. One view and one
  // rule for matching lines, whatever holds the text.
  async function startResult() {
    document.body.classList.add("preview-only", "result");
    const tell = m => { if (window.NATIVE) window.NATIVE.post(m); };
    let text = "", sel = { from: 0, to: 0 }, first = null, drawn = 0, busy = false, again = false, marked = "[]", blocks = [];
    [S.project, S.settings, S.syntaxes] = await Promise.all([api.project(), api.settings(), api.syntaxes()]);
    window.appColours = colourText; colourText(window.__colophonColours);
    S.editor = {
      kind: "native", getText: () => text, selection: () => sel, lineCount: () => linesOf(text).length, setSelection() {}, focus() {},
      scrollTo: line => tell({ type: "line", line }), openFile: path => tell({ type: "open", path }),
      decorate: marks => { const now = JSON.stringify(marks); if (now !== marked) { marked = now; tell({ type: "marks", marks }); } },
    };
    // the block that holds the line is put at the top of the view, as far in as the line is
    const follow = () => { if (first !== null) AppTogether.show($("#liveView"), blocks, first, drawn); };
    // the other way: the window is told what is at the top when the view was moved here
    const together = AppTogether.start({ view: $("#liveView"), text: el("div"), blocks: () => blocks, on: () => !busy,
      editor: () => ({ topPlace: () => null, lineCount: () => 0, showPlace: (place, end) => { first = place; drawn = end; tell({ type: "top", line: place === Infinity ? 0 : place, drawn }); } }) });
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
      // the line at the top of the window's text, with a fraction, and how far it is drawn to its end
      line(n, end = 0) { first = n; drawn = end; together.caretMoved(); if (!busy) follow(); },
      mark(on) { S.settings.mirrorSource = on ? "1" : "0"; S.editor.decorate([]); mirror(sel); },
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
    const told = new Set();        // a build says the same with every look at it
    window.addEventListener("colophon-keeps", e => {
      const { kind, file: name, count, limit, branch } = e.detail, key = [kind, name, count].join("\n"), words = S.words?.history; if (told.has(key) || !words) return; told.add(key);
      const says = kind === "branch" ? words.branchBegun.replace("{{branch}}", () => branch) : kind === "picture" ? words.pictureOut.replace("{{limit}}", limit) : words.fewLeft.replace("{{n}}", count).replace("{{all}}", limit);
      toast(says.replace("{{file}}", () => name), 8000);
    });
    S.channel = new BroadcastChannel("app-preview"); S.channel.onmessage = e => { if (e.data.hello && S.lastHtml) S.channel.postMessage({ html: S.lastHtml }); };
    let commands;
    [S.project, S.schema, S.settings, S.exports, S.syntaxes, S.fileIcons, commands, S.words] = await Promise.all([api.project(), api.settingsSchema(), api.settings(), api.exports(), api.syntaxes(), api.fileIcons(), api.commands(), api.words()]);
    AppColour.configure(S.words.colour);
    const asked = launch && launch.get("open");
    S.alone = !asked && !!launch && launch.get("convert") === "1" && !S.project.mdz;
    S.single = S.alone || launchedSingle(launch, S.project);
    if (S.single) $("#sideBtn").setAttribute("aria-label", S.words.front.folder);
    AppConvert.drops(S.words.front, input => openDrop(input).catch(e => toast(e.message, 5000)));
    takeCommands(commands);
    $("#viewSeg [data-view=convert]").textContent = titleOf("file.convert");
    if (editableFolder()) window.__colophonHost.folderHandled = true;
    useKeys(window.__colophonKeys || api.store.get("shortcuts", {}));
    window.appKeys = own => { useKeys(own); tips(); buildHint(); };
    window.outsidePictures = AppOutsidePicture.start($("#outsidePicture"), { state: S, api, el, setting, added: listAnew, undoTo });
    window.pastePictures($("#editor"), { api, setting, toast, file, state: S, added: listAnew });
    const asks = AppAttach.start({ api, setting, num, ask, toast, dialog: $("#dialog"), document: () => S.cur, place, added: listAnew,
      selected: () => { const { from, to } = S.editor.selection(); return S.editor.getText().slice(from, to); } });
    S.asks = { "insert.image": asks.image, "insert.table": asks.table };
    S.together = AppTogether.start({ view: $("#liveView"), text: $("#editor"), scroller: () => $("#editor .cm-scroller") || $("#editor textarea"), editor: () => S.editor, blocks: blocksNow,
      on: () => flag("scrollTogether") && S.layout === "split" && S.view === "html" && S.renderedFor === S.cur && !!file() && !file().view });
    $("#editor").addEventListener("pointerdown", () => { S.lastSide = "text"; }, { capture: true, passive: true });
    $("#liveView").addEventListener("pointerdown", () => { S.lastSide = "live"; }, { capture: true, passive: true });
    tellUpdate().catch(() => {});                                                // beside the rest: no answer from GitHub is no trouble
    S.hintsSeen = await api.hints().catch(() => null);                          // null: an older server, which cannot remember it
    window.appColours = colourText; colourText(window.__colophonColours);
    mountEditor(""); openArchive(S.project.mdz); markLook(); if (window.__colophonFrame) window.appFrame(window.__colophonFrame);
    startHistory(); $("#historyBtn").onclick = () => COMMANDS["file.history"]();
    $("#createFirstFile").onclick = () => newFile().catch(e => toast(e.message));
    $("#chooseMain").onclick = chooseMain;
    $("#liveMore").onclick = () => showAt($("#liveMore"), ["view.scrollTogether", "view.markSource"].map(c => ({ label: titleOf(c), check: CHECKED[c](), run: COMMANDS[c] })));
    $$("#menus .menu").forEach(b => { b.onclick = () => showAt(b, menuItems(b.dataset.menu)); b.onmouseenter = () => { if (opener && opener !== b && opener.dataset.menu) b.onclick(); }; });
    $("#sideBtn").onclick = COMMANDS["view.sidePanel"]; $("#resultBtn").onclick = COMMANDS["view.preview"]; $("#buildFirst").onclick = () => runBuild();
    $("#tabs").addEventListener("scroll", tabsBeyond); new ResizeObserver(tabsBeyond).observe($("#tabs"));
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
    setLayout(api.store.get("layout", "split")); setView("html"); S.panel = "files"; setSide(!S.single && api.store.get("side", true)); renderSide();
    showProjectStart(); tellLost();
    const front = S.single ? null : await openLast();
    const first = front || S.project.main || (!S.project.mainCandidates?.length && (S.project.tree.find(n => n.kind === "markdown") || S.project.tree[0])?.name);
    if (S.alone) await convert("");
    else if (asked) await window.appOpen(asked);
    else if (first) await window.appOpen(first);
    S.tabsKept = ""; keepTabs();
    if (!S.cur) { renderTabs(); refreshAll(); $("#liveWait").hidden = true; }
    $("#stCore").hidden = await api.live(); $("#stCore").textContent = (await api.live()) ? "core: pdfmd --serve" : "core: fixtures (prototype)";             // what the page really runs on
    if (window.NATIVE) window.NATIVE.post({ type: "ready", live: await api.live() });
    if (await api.live()) scheduleDiskCheck();
    $("#checkBadge").textContent = (await api.checks()).items.length;
  }
  const launch = location.search && new URLSearchParams(location.search);
  if (launch && launch.get("reader") === "1") {
    if (window.__colophonHost?.dropFiles) api.words().then(words => AppConvert.drops(words.front));
    window.openReader(launch.get("open")); return;
  }
  if (launch && launch.get("setup") === "1") { AppSetup.open(api, $("#dialog"), el).catch(e => toast(e.message)); return; }
  start();
  window.__app = S;    // for the self-test only
  if (location.hash.startsWith("#selftest")) document.head.append(el("script", { src: "js/selftest.js" }));
})();
