// Convert works with the same formats and build requests as Export As.
(function (root) {
  "use strict";
  // What pdfmd makes out of a file: everything from Markdown; from Word, OpenDocument and Rich Text files too, but not slides as a PDF and
  // not what the file is already.
  const word = path => /\.(doc[xm]?|odt|ott|rtf)$/i.test(path), ending = path => path.slice(path.lastIndexOf(".") + 1).toLowerCase();
  const archive = path => /\.mdz$/i.test(path);
  function choices(formats, path) {
    // Only the private keys for outside files begin with a slash.
    if (!(archive(path) && path.startsWith("/")) && !word(path) && !/\.(md|markdown|mdown|mkd|mkdn|mdwn)$/i.test(path)) return [];
    return formats.filter(f => !f.id.startsWith("pdf:") && f.id !== "mdz" && !(word(path) && (f.id === "slides-pdf" || f.extension === ending(path))));
  }
  // For several files: what can be made out of every one. A file that is a Word file already does not take Word from the others.
  const common = (formats, paths) => paths.map(path => new Set(choices(formats, path).concat(formats.filter(f => word(path) && f.extension === ending(path)))))
    .reduce((rest, can) => rest.filter(f => can.has(f)), paths.length ? formats : []);
  function row(formats, stars, counts, limit) {
    const ids = formats.map(f => f.id);
    const used = ids.filter(id => !stars.includes(id) && counts[id] > 0);
    return [stars.filter(id => ids.includes(id)), used.sort((a, b) => counts[b] - counts[a]).slice(0, Math.max(0, limit))];
  }
  // Only the server knows whether the name (or a picture folder) is free.
  async function make(file, format, build, linked = false) {
    const stem = file.replace(/\.[^./]+$/, "");
    const original = stem + "." + format.extension;
    for (let n = 1; ; n++) {
      const output = stem + (n === 1 ? "" : "-" + n) + "." + format.extension;
      if (output.toLowerCase() === file.toLowerCase()) continue;
      const result = await build({ file, format: format.id, output, replace: false, ...(linked ? { linked } : {}) });
      if (result.code === "exists" || result.code === "output_is_source") continue;
      return { ...result, original, path: result.outputs?.[0] || output, renamed: n > 1 };
    }
  }
  const targets = (files, chosen) => chosen.size ? files.filter(file => chosen.has(file)) : files;

  // Stop takes effect between files. A job already accepted by the server finishes.
  async function batch(files, format, build, stopped, update, linked) {
    let made = 0, failed = 0;
    for (const file of files) {
      if (stopped()) break;
      update(file);
      let result;
      try { result = await make(file, format, build, linked); }
      catch (e) { result = { ok: false, message: e.message }; }
      if (result.ok) made++; else failed++;
      update(file, result);
    }
    return { made, failed, remaining: files.length - made - failed };
  }

  const binary = path => /\.(doc[xm]?|odt|ott|rtf|pptx|epub|mobi|azw3|kepub|tiff)$/i.test(path);
  const name = path => path.split("/").pop();
  function el(tag, cls, ...kids) {
    const node = document.createElement(tag);
    node.className = cls;
    node.append(...kids);
    return node;
  }
  function button(cls, label, action) {
    const node = el("button", cls, label);
    node.type = "button";
    node.onclick = action;
    return node;
  }
  function sourcePage(text, ctx) {
    const pre = el("pre", "");
    if (!window.AppSyntax) { pre.textContent = text; return pre; }
    const colours = AppSyntax.runs(ctx.syntax ||= AppSyntax.compile(ctx.syntaxes), "markdown", text);
    let end = 0;
    for (const [from, to, role] of colours) {
      pre.append(text.slice(end, from), el("span", "syn-" + role, text.slice(from, to)));
      end = to;
    }
    pre.append(text.slice(end));
    return pre;
  }

  // The server streams pictures and PDFs only. For binary exports use the live
  // rendering of the source, explicitly labelled, without inserting its HTML.
  async function sample(box, source, ctx) {
    const text = ctx.text(source) ?? (await ctx.api.peekFile(source)).text;
    const article = articleText(await ctx.api.renderLive(source, text, false));
    if (!article.childElementCount) throw Error(ctx.words.noPreview);
    box.replaceChildren(article, el("small", "cvApprox", ctx.words.approximate));
  }
  // Only copy text from the inert template. Do not activate scripts or remote images.
  function articleText(html) {
    const template = document.createElement("template");
    template.innerHTML = html;
    const article = el("div", "cvSample");
    for (const node of template.content.querySelectorAll("h1,h2,h3,h4,p,pre,li")) {
      article.append(el(node.localName, "", node.textContent));
    }
    return article;
  }
  async function preview(box, path, ctx, source, bytes) {
    try {
      if (binary(path)) {
        if (source && !word(source)) await sample(box, source, ctx);
        else box.replaceChildren(el("span", "dim", ctx.words.noPreview));
      } else if (/\.pdf$/i.test(path)) {
        const pdf = await AppPdf.load();
        const task = pdf.getDocument(bytes ? { data: new Uint8Array(bytes), isEvalSupported: false } : await ctx.api.rawUrl(path));
        try {
          const page = await (await task.promise).getPage(1);
          const canvas = el("canvas", ""), viewport = page.getViewport({ scale: 756 / page.getViewport({ scale: 1 }).width });
          canvas.width = viewport.width; canvas.height = viewport.height;
          await page.render({ canvasContext: canvas.getContext("2d"), viewport }).promise;
          box.replaceChildren(canvas);
        } finally { await task.destroy(); }
      } else if (/\.(png|jpe?g|svg)$/i.test(path)) {
        const image = new Image();
        const type = /[.]svg$/i.test(path) ? "image/svg+xml" : /[.]png$/i.test(path) ? "image/png" : "image/jpeg";
        image.src = bytes ? URL.createObjectURL(new Blob([bytes], { type })) : await ctx.api.rawUrl(path);
        try { await image.decode(); } finally { if (bytes) URL.revokeObjectURL(image.src); }
        box.replaceChildren(image);
      } else {
        const text = bytes ? new TextDecoder("utf-8", { fatal: true }).decode(bytes) : ctx.text(path) ?? (await ctx.api.peekFile(path)).text;
        if (/\.html?$/i.test(path)) {
          const article = articleText(text);
          if (article.childElementCount) { box.replaceChildren(article); return; }
        }
        box.replaceChildren(/\.(md|markdown)$/i.test(path) ? sourcePage(text, ctx) : el("pre", "", text));
      }
    } catch { box.replaceChildren(el("span", "dim", ctx.words.noPreview)); }
  }

  // The payload comes only from this window's project tree.
  let dragged = null;
  function draggable(node, path) {
    node.draggable = true;
    node.ondragstart = e => {
      dragged = path;
      e.dataTransfer.effectAllowed = "copy";
      e.dataTransfer.setData("application/x-colophon-project", path);
    };
    node.ondragend = () => { dragged = null; };
  }

  const picture = path => /\.(png|jpe?g|gif|svg|webp|bmp|tiff?|ico|avif|heic)$/i.test(path);

  // Take handles during the drop event. A directory reader can return only part of a folder at a time.
  async function dropped(data) {
    const entries = Array.from(data.items || [], item => item.webkitGetAsEntry?.() || item.getAsFile()).filter(Boolean);
    if (!entries.length) return Array.from(data.files, file => ({ file, path: file.name }));
    const files = [];
    async function visit(entry, prefix) {
      const path = prefix + entry.name;
      if (!entry.isDirectory) {
        const file = entry.isFile ? await new Promise((ok, fail) => entry.file(ok, fail)) : entry;
        files.push({ file, path });
        return;
      }
      const reader = entry.createReader();
      for (;;) {
        const children = await new Promise((ok, fail) => reader.readEntries(ok, fail));
        if (!children.length) break;
        for (const child of children) await visit(child, path + "/");
      }
    }
    for (const entry of entries) await visit(entry, "");
    return files;
  }

  function panel(ctx) {
    const { api, words: w } = ctx;
    const status = el("div", "cvStatus"), pages = el("div", "cvPages"), bar = el("div", "cvBar");
    const tab = el("section", "convertTab", status, pages, bar);
    status.setAttribute("role", "status");
    const stars = api.store.get("convertStars", ["pdf", "docx", "md", "txt", "html"]);
    const counts = api.store.get("convertCounts", {});
    // Project paths are relative. Keep the server id apart from the visible name, even for two identical names.
    const outside = new Map();
    const display = file => outside.get(file)?.name || file;
    function register(info) {
      const key = "/" + info.id + "/" + info.name;
      outside.set(key, info);
      return key;
    }
    function badge(file) {
      const remove = button("cvAction", "×", async () => {
        if (running) return;
        remove.disabled = true;
        try {
          await api.dropOutside(outside.get(file).id);
          desktop?.("forget", { upload: outside.get(file).id });
          outside.delete(file);
          showFiles(files.filter(path => path !== file));
        } catch (e) { status.textContent = e.message; remove.disabled = false; }
      });
      remove.title = w.remove.replace("{name}", name(file));
      remove.setAttribute("aria-label", remove.title);
      return el("small", "cvOutside", el("span", "", w.outside), remove);
    }
    const link = path => button("cvName", name(path), () => ctx.open(path));
    let observer, source, formats, running = false, selected;
    function card(path, result) {
      const paper = el("div", "cvPaper");
      if (outside.has(path)) return el("div", "cvPage", el("div", "cvPaper", name(path)), badge(path));
      const page = el("div", "cvPage", paper, link(path), el("small", "", result?.renamed ? w.taken.replace("{name}", name(result.original)) : ""));
      preview(paper, path, ctx, result && source);
      return page;
    }
    const programs = api.store.get("convertPrograms", {});
    // An office file becomes a PDF in one way only. A choice that is not offered for a file is not sent with it.
    const offered = (f, path) => (word(path) && f.office) || f.programs || [];
    const selectable = f => targets(files, chosen).some(path => offered(f, path).length > 1);
    const programTitle = name => ctx.formats.flatMap(f => f.programs || []).find(p => p.name === name)?.title || name;
    function convert(request) {
      const program = programs[request.format], f = ctx.formats.find(f => f.id === request.format);
      const item = outside.get(request.file);
      const file = request.file;
      if (item) request = { outside: item.id, format: request.format, keep: false, linked: request.linked, run: request.run, chapters: request.chapters };
      return ctx.build(program && offered(f, file).some(p => p.name === program) ? { ...request, program } : request).then(answer => { lost(answer.kept?.gone || []); return answer; });
    }
    // The server let the oldest downloads go: their rows say so, and a dead link does not stay.
    function lost(ids) {
      for (const [file, answer] of results) if (answer.result && ids.includes(answer.result.id)) {
        results.set(file, { ...answer, result: null, gone: true });
        if (items.has(file)) paint(file, files.indexOf(file));
      }
    }
    function programMenu(f, anchor, again) {
      if (!selectable(f) || running) return;
      const d = el("dialog", "cvPrograms"), rect = anchor.getBoundingClientRect();
      d.setAttribute("aria-label", w.madeBy + " " + title(f));
      for (const p of [{ name: "", title: w.auto, found: true }, ...f.programs]) {
        const b = button("", el("span", "", p.title), () => {
          d.close();
          if ((programs[f.id] || "") === p.name) return;
          if (p.name) programs[f.id] = p.name; else delete programs[f.id];
          api.store.set("convertPrograms", programs);
          again?.();
        });
        b.setAttribute("aria-pressed", (programs[f.id] || "") === p.name);
        if (!p.found) { b.disabled = true; b.append(el("small", "", w.missing)); }
        d.append(b);
      }
      d.append(el("small", "dim", w.remember.replace("{format}", title(f))));
      d.onclick = e => {
        const r = d.getBoundingClientRect();
        if (e.target === d && (e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom)) d.close();
      };
      d.onkeydown = e => {
        if (!["ArrowDown", "ArrowUp"].includes(e.key)) return;
        e.preventDefault();
        const buttons = [...d.querySelectorAll("button:enabled")];
        buttons[(buttons.indexOf(e.target) + (e.key === "ArrowDown" ? 1 : -1) + buttons.length) % buttons.length].focus();
      };
      d.onclose = () => d.remove();
      tab.append(d); d.showModal();
      d.style.left = Math.max(4, Math.min(innerWidth - d.offsetWidth - 5, rect.left)) + "px";
      d.style.top = Math.max(4, rect.bottom + d.offsetHeight < innerHeight ? rect.bottom + 4 : rect.top - d.offsetHeight - 4) + "px";
      d.querySelector('[aria-pressed=true]:enabled')?.focus();
    }
    function writer(f, used, again) {
      const id = used || programs[f.id], label = id ? programTitle(id) : w.auto;
      const b = button("cvWriter", w.madeBy + " " + label + " ⌄", () => programMenu(f, b, again));
      b.setAttribute("aria-haspopup", "dialog");
      return b;
    }
    function showWriter(f, used) {
      head.querySelector(".cvWriter")?.remove();
      if (f && selectable(f)) head.insertBefore(writer(f, used, () => run(f)), undo);
    }
    let receipts = [];
    const undo = button("cvAction", w.undo, async () => {
      if (running || building) return;
      running = true; undo.disabled = bar.inert = chooseFiles.disabled = true;
      try {
        const { moved, left } = await api.undoExports(receipts);
        const message = [w.undone.replace("{n}", moved.length), ...left.map(r => r.file + " — " + (w.reasons[r.why] || w.left))].join(" · ");
        status.textContent = status.title = message;
        if (files.length === 1 && !outside.has(source) && moved.length) pages.replaceChildren(card(source));
        for (const [file, result] of results) if (moved.includes(result.path)) {
          results.delete(file); paint(file, files.indexOf(file));
        }
        folders();
        offerUndo([]); showWriter();
        await ctx.refresh();
      } catch (e) { status.textContent = e.message; }
      finally { running = false; undo.disabled = bar.inert = chooseFiles.disabled = false; }
    });
    function offerUndo(ids) {
      receipts = ids.filter(Boolean);
      undo.hidden = !receipts.length;
    }
    offerUndo([]);
    // Pictures that an office file only links to stay out until the person asks for them.
    const note = el("div", "cvLinked");
    note.setAttribute("role", "status");
    function offerLinked(names, include) {
      const all = [...new Set(names)];
      note.hidden = !all.length;
      if (!all.length) { note.replaceChildren(); return; }
      const says = el("span", "", w.linked.replace("{names}", () => all.slice(0, 3).join(", ") + (all.length > 3 ? " …" : "")));
      says.title = all.join("\n");
      const go = button("cvAction", w.include, include);
      go.title = w.includeHelp;
      note.replaceChildren(says, go);
    }
    offerLinked([]);
    // Few places for downloads are left: say so before the first one goes, and take a larger number here.
    const places = el("div", "cvLinked cvPlaces");
    places.setAttribute("role", "status");
    function sayPlaces(kept, run) {
      const others = [...results.values()].some(r => r.gone || r.result && r.run !== run);
      places.hidden = !(kept?.few && others);
      if (places.hidden) { places.replaceChildren(); return; }
      const says = el("span", "", w.fewKept.replace("{limit}", kept.limit).replace("{n}", kept.count));
      says.title = says.textContent;
      places.replaceChildren(says, button("cvAction", w.keepMore, () => askPlaces(kept.limit)));
    }
    places.hidden = true;
    // What was dropped or chosen and did not come in, by name: nothing else on the page changes then, so it is said over its whole width.
    const refused = el("div", "cvLinked cvRefused");
    refused.setAttribute("role", "alert"); refused.hidden = true;
    function sayRefused(names, errors) {
      const all = [...new Set(names)], lines = [...errors];
      if (all.length) lines.unshift(w.unsupported.replace("{names}", () => all.slice(0, 3).join(", ") + (all.length > 3 ? " …" : "")));
      refused.hidden = !lines.length; refused.title = all.length > 3 ? all.join("\n") : "";
      refused.replaceChildren(...lines.map(line => el("span", "", line)));
    }
    function askPlaces(limit) {
      const input = el("input", ""), said = el("p", "cvError");
      input.type = "number"; input.min = input.step = 1; input.value = limit * 2;
      const d = el("dialog", "cvDialog", el("h2", "", w.keepMore.replace("…", "")), el("label", "cvKeep", w.keepLabel, input), el("p", "dim", w.keepHelp), said);
      const apply = button("cvAction", w.apply, async () => {
        apply.disabled = true;
        try {
          const { limit: now } = await api.keepResults(input.valueAsNumber);
          d.close(); sayPlaces(); status.textContent = w.keepNow.replace("{n}", now);
        } catch (e) { said.textContent = e.message; apply.disabled = false; }
      });
      input.oninput = () => { apply.disabled = !input.validity.valid || !input.value; };
      input.onkeydown = e => { if (e.key === "Enter" && !apply.disabled) { e.preventDefault(); apply.click(); } };
      d.append(button("cvAction", w.cancel, () => d.close()), apply);
      d.onclose = () => d.remove();
      tab.append(d); d.showModal(); input.select();
    }
    // The result without them goes first, when it is unchanged and a bin is there, so that the new one gets its name.
    async function include(f, only) {
      if (running || building) return;
      offerLinked([]);
      if (receipts.length) await api.undoExports(receipts).catch(() => {});
      await run(f, true, only);
    }
    // The editor owns the last result. Leaving this view discards the DOM, never its receipt.
    const beside = ctx.beside;
    function showBeside() {
      const { last } = beside.state;
      status.hidden = true;
      if (!last) {
        pages.replaceChildren(el("div", "cvPrompt", el("strong", "", w.pickTitle), el("span", "dim", w.pickOne)));
        return;
      }
      const page = card(last.path, last);
      const row = el("div", "cvMade", link(last.path), el("span", "", w.beside));
      if (last.undo) row.append(button("cvAction", w.undo, async () => {
        if (running || beside.occupied(last.path)) return;
        running = true;
        try {
          const { moved, left } = await api.undoExports([last.undo]);
          if (moved.includes(last.path)) {
            delete beside.state.last;
            pages.classList.remove("cvStale");
            showBeside();
            await ctx.refresh();
          } else {
            status.hidden = false;
            status.textContent = w.reasons[left[0]?.why] || w.left;
          }
        } catch (e) { status.hidden = false; status.textContent = e.message; }
        finally { running = false; }
      }));
      row.append(button("cvAction cvAgain", w.again, () => run(last.format)));
      page.children[1].replaceWith(row);
      pages.replaceChildren(page);
      tab.changed();
    }
    tab.changed = () => {
      const last = beside.state.last;
      if (!last || running) return;
      const changed = last.text !== beside.text();
      pages.classList.toggle("cvStale", changed);
      const row = pages.querySelector(".cvMade");
      if (!row) return;
      row.querySelector("span").textContent = changed ? w.changedText : w.beside;
      row.querySelectorAll("button.cvAction").forEach(b => { b.hidden = changed !== b.classList.contains("cvAgain"); });
    };
    async function besideText(f) {
      const { state } = beside, before = beside.text();
      status.hidden = false;
      const answer = await convert({ file: source, format: f.id, keep: false });
      if (!answer.ok) throw Error(answer.summary || answer.message || w.failed);
      const result = answer.result;
      try {
        const save = async (output, token = "") => {
          if (beside.occupied(output)) return { code: "exists" };
          try {
            const receipt = await api.saveResult(result.id, output, token);
            return { ok: true, outputs: [receipt.file], again: receipt.again, undo: receipt.undo };
          } catch (e) {
            if (e.code === "exists" || e.code === "output_is_source") return { code: e.code };
            throw e;
          }
        };
        const old = state.last;
        let saved;
        if (old?.format.id === f.id && old.again) {
          const same = await save(old.path, old.again);
          if (same.ok) saved = { ...same, path: old.path };
        }
        if (!saved) saved = await make(source, f, ({ output }) => save(output));
        state.last = { ...saved, format: f, text: before };
        await ctx.refresh();
        if (tab.isConnected) { remember(f); showBeside(); }
      } finally { release(result); }
    }
    async function run(f, linked = false, only = null) {
      if (running || building) return;
      if (beside && f.id === "pdf") return beside.pdf();
      running = true;
      offerUndo([]); showWriter(); offerLinked([]); status.title = "";
      status.replaceChildren(w.running);
      bar.inert = true; chooseFiles.hidden = true;
      try {
        if (beside) return await besideText(f);
        if (order.active()) {
          const chapters = targets(files, chosen);
          const upload = chapters.find(path => outside.has(path));
          if (upload) return await combinedDownload(chapters, upload, f);
          const result = await make(chapters[0], f, request => convert({ ...request, chapters }));
          if (!result.ok) throw Error(result.summary || result.message || w.failed);
          offerUndo([result.undo]); remember(f);
          status.replaceChildren("✓ ", link(result.path), el("span", "cvSaved", " " + w.saved));
          showWriter(f, result.engine);
          await ctx.refresh();
          return;
        }
        if (files.length > 1 || outside.has(source)) { await runMany(f, null, linked, only); return; }
        const result = await make(source, f, convert, linked);
        if (!result.ok) throw Error(result.summary || result.message || w.failed);
        offerUndo([result.undo]);
        remember(f);
        pages.replaceChildren(card(source), card(result.path, result));
        status.replaceChildren("✓ ", link(result.path), el("span", "cvSaved", " " + w.saved));
        showWriter(f, result.engine);
        offerLinked(result.linked || [], () => include(f));
      } catch (e) { status.replaceChildren(e.message); }
      finally {
        running = false; bar.inert = false; chooseFiles.hidden = false;
        if (beside) tab.changed();
      }
    }
    const title = f => w.titles[f.id] || f.title.replace(/ \(\.[^)]+\)$/, "");
    let cancelHold;
    function formatButton(f) {
      let timer, comparison, suppress = false;
      const b = button("cvFormat", title(f), e => {
        if (suppress && e.detail) { suppress = false; return; }
        run(f);
      });
      b.title = order.active() ? title(f) : targets(files, chosen).some(file => outside.has(file)) ? w.holdOutside : w.hold;
      function begin() {
        if (running || catalogue || building || order.active()) return;
        cancelHold?.();
        suppress = false;
        cancelHold = end;
        timer = setTimeout(() => {
          const file = targets(files, chosen)[0];
          const paper = el("div", "cvPaper"), label = el("span", "", title(f));
          comparison = el("div", "cvHold", card(file), el("div", "cvPage", paper, label));
          tab.insertBefore(comparison, bar);
          tab.classList.add("cvHolding");
          head.append(el("div", "cvReturn", w.release));
          requestPreview(file, f, paper, r => { label.textContent = r.name; });
          suppress = true;
        }, 410);
      }
      function end() {
        clearTimeout(timer);
        if (cancelHold === end) cancelHold = null;
        if (!comparison) return;
        comparison.remove(); comparison = null;
        if (building) bar.inert = true;
        tab.classList.remove("cvHolding");
        head.querySelector(".cvReturn")?.remove();
        clearPreview();
      }
      b.onpointerdown = e => {
        if (e.button || !e.isPrimary) return;
        b.setPointerCapture(e.pointerId);
        begin();
      };
      b.onpointerup = e => {
        if (!b.contains(document.elementFromPoint(e.clientX, e.clientY))) suppress = true;
        end();
      };
      b.onpointercancel = b.onlostpointercapture = b.onblur = end;
      b.oncontextmenu = e => {
        if (!selectable(f) && !comparison) return;
        e.preventDefault();
        if (!comparison) programMenu(f, b);
      };
      b.onkeydown = e => {
        if (e.key === " ") { e.preventDefault(); if (!e.repeat) begin(); }
        if (e.key === "Escape") end();
      };
      b.onkeyup = e => {
        if (e.key !== " " || cancelHold !== end) return;
        e.preventDefault(); end();
        if (!suppress) run(f);
      };
      return b;
    }
    function draw() {
      const strip = el("div", "cvStrip");
      (formats.length === 1 ? [[formats[0].id]] : row(formats, stars, counts, ctx.limit())).forEach((ids, i) => {
        if (!ids.length) return;
        const group = el("div", "cvGroup");
        if (formats.length > 1) group.append(el("small", "", i ? w.used : "★ " + w.starred));
        for (const id of ids) {
          const f = formats.find(item => item.id === id);
          const b = formatButton(f);
          const icon = new Image();
          icon.alt = "";
          icon.src = "convert/" + id.replace("+", "-plus-").replace(":", "-") + ".svg";
          b.prepend(icon);
          if (selected === id) b.classList.add("chosen");
          group.append(b);
        }
        strip.append(group);
      });
      bar.replaceChildren(strip);
      observer?.disconnect();
      if (formats.length === 1) return;
      const more = button("cvMore cvFormat", w.more, () => pick(more));
      more.prepend(el("span", "cvGrid", ...Array.from({ length: 9 }, () => el("i", ""))));
      const next = button("cvNext", "›", () => {
        if (strip.scrollLeft + strip.clientWidth >= strip.scrollWidth - 1) strip.scrollLeft = 0;
        else strip.scrollLeft += strip.clientWidth;
      });
      next.setAttribute("aria-label", w.next);
      bar.append(next, more);
      strip.onwheel = e => {
        if (!e.deltaX && e.deltaY && strip.scrollWidth > strip.clientWidth) {
          e.preventDefault(); strip.scrollLeft += e.deltaY;
        }
      };
      bar.onkeydown = e => {
        const buttons = [...bar.querySelectorAll(".cvFormat")], i = buttons.indexOf(e.target);
        if (i < 0 || !["ArrowLeft", "ArrowRight"].includes(e.key)) return;
        e.preventDefault();
        buttons[i + (e.key === "ArrowRight" ? 1 : -1)]?.focus();
      };
      const resize = () => {
        next.hidden = strip.scrollWidth <= strip.clientWidth;
        next.textContent = strip.scrollLeft + strip.clientWidth >= strip.scrollWidth - 1 ? "‹" : "›";
      };
      strip.onscroll = resize;
      observer = new ResizeObserver(resize);
      observer.observe(strip);
    }

    function group(f) {
      if (["pdf", "pdf-cropped", "ps"].includes(f.id)) return 0;
      if (f.id === "docx" || f.menu[1] === "Documents") return 1;
      if (f.menu[1] === "Slides") return 2;
      if (f.id === "html" || f.menu[1] === "Web") return 3;
      if (f.menu[1] === "E-books") return 4;
      if (f.id === "md" || f.menu[1] === "Plain text and Markdown") return 5;
      if (/wiki|jira|bbcode|muse/.test(f.id)) return 6;
      if (["latex", "typst", "context", "texinfo", "ms"].includes(f.id)) return 7;
      if (f.menu[1] === "Markup") return 8;
      if (f.menu[1] === "Pictures" || f.menu[0] === "Cropped") return 10;
      return 9;
    }

    function pick(anchor) {
      const input = el("input", "cvSearch"), groups = el("div", "cvGroups"), list = el("div", "cvList");
      const d = el("dialog", "cvPicker", input, groups, list);
      input.type = "search";
      input.placeholder = w.search.replace("{count}", formats.length);
      input.setAttribute("aria-label", input.placeholder);
      d.setAttribute("aria-label", w.more);
      let current = stars.length ? -1 : 0;
      const members = i => formats.filter(f => i === -1 ? stars.includes(f.id) : group(f) === i);
      function categories() {
        groups.replaceChildren();
        [w.starred, ...w.groups].forEach((label, index) => {
          const i = index - 1, count = members(i).length;
          if (!count && i !== -1) return;
          const b = button("", el("span", "", label), () => {
            current = i; input.value = ""; showList(); list.scrollTop = 0;
          });
          b.dataset.group = i;
          b.append(el("span", "dim", String(count)));
          groups.append(b);
        });
      }
      function showList() {
        const q = input.value.trim().toLowerCase();
        for (const b of groups.children) b.classList.toggle("chosen", !q && +b.dataset.group === current);
        const matches = q ? formats.filter(f => [title(f), f.id, "." + f.extension].some(s => s.toLowerCase().includes(q))) : members(current);
        list.replaceChildren();
        if (!matches.length) list.append(el("p", "dim", w.empty));
        for (const f of matches) {
          const go = button("cvGo", title(f), () => { d.close(); run(f); });
          go.append(el("span", "dim", " ." + f.extension));
          const on = stars.includes(f.id);
          const star = button("cvStar", on ? "★" : "☆", () => {
            if (on) stars.splice(stars.indexOf(f.id), 1); else stars.push(f.id);
            api.store.set("convertStars", stars);
            categories(); showList(); draw();
            ([...list.querySelectorAll(".cvStar")].find(b => b.dataset.id === f.id) || input).focus();
          });
          star.dataset.id = f.id;
          star.setAttribute("aria-label", (on ? w.unstar : w.star) + " " + title(f));
          star.setAttribute("aria-pressed", on);
          const choice = el("div", "cvChoice", go, star);
          if (selectable(f)) {
            const by = button("cvBy", "›", () => programMenu(f, by, showList));
            by.setAttribute("aria-label", w.madeBy + " " + title(f));
            choice.insertBefore(by, star);
            go.oncontextmenu = e => { e.preventDefault(); by.click(); };
          }
          list.append(choice);
        }
      }
      input.oninput = showList;
      input.onkeydown = e => {
        if (e.key === "Escape") { e.preventDefault(); d.close(); }
        if (e.key === "Enter") { e.preventDefault(); list.querySelector(".cvGo")?.click(); }
        if (e.key === "ArrowDown") list.querySelector(".cvGo")?.focus();
      };
      d.onclick = e => {
        const rect = d.getBoundingClientRect();
        if (!e.detail || e.target !== d) return;
        if (e.clientX < rect.left || e.clientX > rect.right || e.clientY < rect.top || e.clientY > rect.bottom) d.close();
      };
      d.onclose = () => { d.remove(); if (!running) bar.querySelector(".cvMore")?.focus(); };
      categories(); showList(); tab.append(d); d.showModal();
      const rect = anchor.getBoundingClientRect();
      d.style.left = Math.max(4, Math.min(innerWidth - d.offsetWidth - 4, rect.right - d.offsetWidth)) + "px";
      d.style.bottom = innerHeight - rect.top + 16 + "px";
      input.focus();
    }
    const picker = el("input", "");
    picker.type = "file"; picker.multiple = picker.hidden = true;
    picker.accept = ".mdz,.md,.markdown,.mdown,.mkd,.mkdn,.mdwn,.doc,.docx,.docm,.odt,.ott,.rtf";
    const browse = button("cvAction", w.chooseFiles, () => picker.click());
    async function take(input, target) {
      if (running || building) return;
      const added = [], errors = [], left = [];
      sayRefused([], []);
      tab.inert = true;
      try {
        const entries = await input;
        if (entries.length && entries.every(({ path }) => /\.pdf$/i.test(path))) {
          pdfTable();
          await table.add(entries.map(e => e.file));
          return;
        }
        const documents = entries.filter(({ path }) => archive(path) || choices(ctx.formats, path).length);
        const pictures = entries.filter(({ path }) => picture(path));
        // A folder brings much that nobody chose; only what was given by itself is named.
        left.push(...entries.filter(entry => !documents.includes(entry) && !pictures.includes(entry) && !entry.path.includes("/")).map(({ path }) => path));
        async function attach(key, prefix, missing) {
          let count = 0;
          for (const { file, path } of pictures) {
            if (!path.startsWith(prefix) || (missing && !missing.some(p => name(p) === file.name))) continue;
            try {
              await api.takeOutside(file, missing ? file.name : path.slice(prefix.length), outside.get(key).id);
              count++;
            } catch (e) { errors.push(e.message); }
          }
          return count;
        }
        for (const { file, path } of documents) {
          try {
            const key = register(await api.takeOutside(file));
            added.push(key);
            if (!word(path) && !archive(path)) await attach(key, path.slice(0, path.lastIndexOf("/") + 1));
          } catch (e) { errors.push(archive(path) ? file.name + ": " + e.message : e.message); }
        }
        if (!documents.length) {
          let used = 0;
          const answers = active && catalogue ? [[active.file, active]] : [...results];
          for (const [key, answer] of answers) {
            if (target && target !== key) continue;
            const missing = answer.leftOut?.missing;
            if (!missing?.length || !outside.has(key) || archive(key)) continue;
            const count = await attach(key, "", missing);
            if (count && answer === active) answer.retry();
            else if (count) await run(answer.format, false, [key]);
            used += count;
          }
          if (!used && !errors.length) left.splice(0, left.length, ...entries.map(({ path }) => path));
        }
        if (added.length) showFiles([...new Set([...files, ...added])], added);
        sayRefused(left, errors);
      } catch (e) { sayRefused([], [e.message]); }
      finally { tab.inert = false; }
    }
    function importFiles(data) {
      if (host?.convertSelection && data.files.length && !Array.from(data.items || []).some(i => i.webkitGetAsEntry?.()?.isDirectory))
        host.convertSelection(Array.from(data.files));
      else take(data.items ? dropped(data) : Array.from(data.files, file => ({ file, path: file.name })));
    }
    picker.onchange = () => { importFiles(picker); picker.value = ""; };
    const chooseFiles = button("cvAction", w.projectFiles, pickFiles);
    const all = button("cvAction", w.all, () => { chosen.clear(); anchor = null; selection(); });
    const stop = button("cvAction", w.stop, () => {
      stopping = true;
      stop.disabled = true;
      stop.textContent = w.stopping;
    });
    const head = el("div", "cvHead", status, undo, all, browse, picker, chooseFiles, stop);
    const host = window.__colophonHost, desktop = host?.desktop;
    const saves = el("div", "cvSaves");
    let latest = [];
    function clearSaved() {
      for (const saved of latest) desktop("release", { key: saved.key });
      if (pages.classList.contains("cvPair")) {
        pages.classList.remove("cvPair");
        pages.classList.add("cvMany");
        paint(source, 0);
        pages.replaceChildren(items.get(source));
      }
      latest = [];
      saves.replaceChildren();
      head.classList.remove("cvHasSaved");
    }
    function savedName(saved) {
      return /\.(md|markdown|txt|pdf)$/i.test(saved.name)
        ? button("cvName", saved.name, () => desktop("open", { key: saved.key })) : saved.name;
    }
    function showPair(saved) {
      const item = items.get(source);
      const thumbnail = item.querySelector(".cvPaper");
      const original = card(source);
      // Reuse the rendered result, including any canvas, without a second fetch.
      const placeholder = thumbnail.cloneNode(false);
      placeholder.onclick = thumbnail.onclick;
      thumbnail.replaceWith(placeholder);
      thumbnail.disabled = true;
      thumbnail.removeAttribute("aria-pressed");
      thumbnail.setAttribute("aria-label", saved.name);
      original.firstChild.replaceChildren(el("span", "dim", ending(source).toUpperCase()));
      if (!word(source)) api.outsideSample(outside.get(source).id).then(({ text }) => {
        if (text && original.isConnected) original.firstChild.replaceChildren(sourcePage(text, ctx));
      }).catch(() => {}); // The file kind stays if the upload is gone.
      original.firstChild.after(el("span", "cvCaption", display(source)));
      const output = el("div", "cvPage", thumbnail, el("span", "cvCaption", savedName(saved)), el("small", ""));
      pages.classList.remove("cvMany");
      pages.classList.add("cvPair");
      pages.replaceChildren(original, output);
      const omissions = item.querySelector(".cvOmitted");
      if (omissions) output.lastChild.append(omissions);
    }
    function savedLine(list, summary) {
      const last = list.at(-1);
      if (!last) return;
      latest = list;
      const show = button("cvAction cvShow", w.showFolder, () => desktop("show", { key: last.key }));
      const back = button("cvAction cvDesktopUndo", w.undo, async () => {
        if (running || building) return;
        back.disabled = running = true;
        let moved = 0;
        try {
          for (const { key } of list) if ((await desktop("undo", { key })).moved) moved++;
          status.textContent = w.undone.replace("{n}", moved) + (moved < list.length ? " · " + w.keptChanges : "");
          clearSaved();
        } finally { running = false; }
      });
      const label = savedName(last);
      if (files.length === 1) showPair(last);
      const where = last.mode === "beside" && !last.fallback ? w.savedBeside : w.savedIn;
      status.replaceChildren(list.length > 1 || summary.failed || summary.remaining ? status.textContent + " · " : "✓ ",
        label, " " + where.replace("{folder}", last.folder));
      if (list.some(r => r.fallback)) status.append(" · " + w.usedDownloads);
      status.title = status.textContent;
      head.classList.add("cvHasSaved");
      saves.replaceChildren(show, back);
    }
    if (desktop && !beside) {
      const menu = el("div", "cvDestinations");
      menu.hidden = true;
      function close() { menu.hidden = true; target.setAttribute("aria-expanded", "false"); }
      const target = button("cvAction cvDestination", w.saveTo + " ⌄", async () => {
        if (!menu.hidden) return close();
        const choice = await desktop("mode");
        menu.replaceChildren(...Object.entries(w.destinations).map(([mode, title]) => {
          const item = button("", title, async () => {
            close(); target.focus();
            if ((await desktop("mode", { mode })).failed) status.textContent = w.cannotSave;
          });
          item.setAttribute("aria-pressed", choice.mode === mode);
          if (mode === "folder" && choice.folder) item.title = choice.folder;
          return item;
        }));
        menu.hidden = false;
        target.setAttribute("aria-expanded", "true");
        menu.querySelector("[aria-pressed=true]")?.focus();
      });
      close();
      const box = el("div", "cvSaveTo", target, menu);
      box.onkeydown = e => { if (e.key === "Escape") { close(); target.focus(); } };
      box.onfocusout = e => { if (!box.contains(e.relatedTarget)) close(); };
      head.append(saves, box);
    }
    const filesView = button("", w.files, () => leave());
    const formatsView = button("", w.formats, () => order.active() ? pick(formatsView) : enter());
    const mapView = button("", w.map, showMap);
    mapView.setAttribute("aria-pressed", false);
    let table;
    const pdfView = button("", w.trays.view, pdfTable);
    pdfView.title = w.trays.hint;
    pdfView.setAttribute("aria-pressed", false);
    function pdfTable() {
      if (running || building || tab.classList.contains("ptActive")) return;
      leave();
      if (!table) { table = AppTrays.panel(ctx, el, button); tab.append(table); }
      tab.classList.remove("cvAlone");
      tab.classList.add("ptActive");
      const destination = head.querySelector(".cvSaveTo");
      if (destination) table.querySelector(".ptHead").append(destination);
      filesView.setAttribute("aria-pressed", false);
      pdfView.setAttribute("aria-pressed", true);
      views.hidden = false;
    }
    const views = el("div", "cvViews", filesView, formatsView, mapView, pdfView);
    filesView.setAttribute("aria-pressed", true);
    formatsView.setAttribute("aria-pressed", false);
    head.insertBefore(views, undo);
    tab.prepend(head, el("div", "cvNotes", refused, note, places));
    all.hidden = stop.hidden = true;
    let files = [], anchor = null, stopping = false;
    const order = root.AppChapters.start({ w, el, button, status, busy: () => running || building,
      refresh: (paths, keep) => showFiles(paths, [...chosen], keep) });
    const chosen = new Set(), items = new Map(), results = new Map();

    let catalogue, active, waiting, building = false;
    const release = result => { if (result) api.discardResult(result.id).catch(() => {}); };

    // A choice replaces any waiting choice. A running build finishes, even if the tab has gone.
    async function requestPreview(file, format, box, ready, linked = false, retry) {
      release(active?.result);
      active = waiting = { file, format, box, ready, linked, retry };
      box.textContent = w.running;
      if (building) return;
      building = true; bar.inert = !cancelHold;
      try {
        while (waiting) {
          const choice = waiting;
          waiting = null;
          try {
            const answer = await convert({ file: choice.file, format: choice.format.id, keep: false, linked: choice.linked });
            if (choice !== active) { release(answer.result); continue; }
            choice.leftOut = answer.leftOut;
            if (!answer.ok || !answer.result) throw Error(answer.summary || answer.message || w.failed);
            const r = choice.result = answer.result;
            choice.names = answer.linked || [];
            if (/[.](docx|epub|pptx|odt)$/i.test(r.name)) {
              const { paragraphs } = await api.resultText(r.id);
              if (choice !== active) continue;
              const article = el("div", "cvSample");
              for (const [tag, text] of paragraphs) article.append(el(/^h[1-4]$/.test(tag) ? tag : "p", "", text));
              choice.box.replaceChildren(paragraphs.length ? article : w.noPreview);
            } else {
              const bytes = await api.resultBytes(r.id, r.files?.[0]);
              if (choice !== active) continue;
              await preview(choice.box, r.name, ctx, outside.has(choice.file) ? null : choice.file, bytes);
            }
            if (choice === active) choice.ready(r);
          } catch (e) {
            if (choice === active) {
              choice.box.textContent = e.message;
              if (choice.retry) choice.box.append(omissions(choice.file, choice.leftOut));
            }
          }
        }
      } finally { building = false; if (!running) bar.inert = false; }
    }
    function clearPreview() {
      release(active?.result);
      active = waiting = null;
    }
    function leave() {
      if (tab.classList.contains("ptActive")) {
        tab.classList.remove("ptActive");
        const destination = table.querySelector(".cvSaveTo");
        if (destination) head.append(destination);
        if (ctx.alone && !files.length) tab.classList.add("cvAlone");
        pdfView.setAttribute("aria-pressed", false);
        filesView.setAttribute("aria-pressed", true);
      }
      if (running || !catalogue) return;
      closeCatalogue();
    }
    let routeObserver;
    function showMap() {
      if (running || !files.length || catalogue?.classList.contains("cvMap")) return;
      leave(); cancelHold?.();
      const inputs = el("div", "cvInputs", el("h3", "", w.files));
      for (const path of targets(files, chosen)) inputs.append(el("div", "", display(path)));
      const writers = el("div", "cvWriters"), outputs = el("div", "cvOutputs");
      const diagram = el("div", "cvDiagram", inputs, writers, outputs);
      const ns = "http://www.w3.org/2000/svg", svg = document.createElementNS(ns, "svg");
      svg.setAttribute("aria-hidden", "true");
      diagram.prepend(svg);
      catalogue = el("div", "cvMap", diagram);
      tab.append(catalogue);
      tab.classList.add("cvBrowsing");
      chooseFiles.hidden = all.hidden = true;
      filesView.setAttribute("aria-pressed", false);
      mapView.setAttribute("aria-pressed", true);

      // Each node groups writers with identical routes. The list comes from the running server.
      const routes = new Map();
      const paths = targets(files, chosen);
      for (const f of formats) for (const p of f.programs || []) {
        if (!paths.some(path => offered(f, path).some(q => q.name === p.name))) continue;
        if (!routes.has(p.name)) routes.set(p.name, { ...p, targets: [] });
        routes.get(p.name).targets.push(f);
      }
      const families = new Map();
      for (const p of routes.values()) {
        const key = p.targets.map(f => f.id).join(" ");
        if (!families.has(key)) families.set(key, { programs: [], targets: p.targets });
        families.get(key).programs.push(p);
      }
      let selected;
      const groups = new Map();
      function connect(from, to, node, dashed) {
        const area = diagram.getBoundingClientRect(), a = from.getBoundingClientRect(), b = to.getBoundingClientRect();
        const x = a.right - area.left, y = a.top + a.height / 2 - area.top;
        const u = b.left - area.left, v = b.top + b.height / 2 - area.top, mid = (x + u) / 2;
        const path = document.createElementNS(ns, "path");
        path.setAttribute("d", "M" + x + " " + y + " C" + mid + " " + y + " " + mid + " " + v + " " + u + " " + v);
        path.style.stroke = node.style.getPropertyValue("--route");
        if (dashed) path.setAttribute("stroke-dasharray", "5 5");
        svg.append(path);
      }
      function lines() {
        svg.replaceChildren();
        for (const family of families.values()) {
          if (selected && selected !== family) continue;
          const dashed = !family.programs.some(p => p.found);
          connect(inputs, family.node, family.node, dashed);
          for (const i of new Set(family.targets.map(group))) if (groups.has(i)) connect(family.node, groups.get(i), family.node, dashed);
        }
      }
      function drawOutputs() {
        groups.clear(); outputs.replaceChildren();
        const visible = selected ? selected.targets : formats;
        w.groups.forEach((label, i) => {
          const members = visible.filter(f => group(f) === i);
          if (!members.length) return;
          const section = el("section", "", el("h3", "", label));
          groups.set(i, section);
          for (const f of members) {
            const b = button("", title(f), () => { leave(); enter(f); });
            b.dataset.format = f.id;
            const by = (f.programs || []).filter(p => routes.get(p.name)?.targets.includes(f));
            if (by.length && !by.some(p => p.found)) b.className = "dim";
            b.title = by.map(p => p.title).join(", ") || title(f);
            section.append(b);
          }
          outputs.append(section);
        });
        lines();
      }
      let index = 0;
      for (const family of families.values()) {
        const names = family.programs.map(p => p.title);
        const label = names.length > 3 ? (family.targets.some(f => f.id === "slides-pdf") ? w.latex : w.engines).replace("{n}", names.length) : names.join(" · ");
        const b = family.node = button("", label, () => {
          selected = selected === family ? null : family;
          for (const item of families.values()) item.node.setAttribute("aria-pressed", item === selected);
          drawOutputs();
        });
        b.setAttribute("aria-pressed", false);
        b.style.setProperty("--route", "hsl(" + (212 + 97 * index++) % 360 + " 62% 57%)");
        b.title = names.join(", ");
        if (names.length > 3) b.append(el("small", "", family.programs.filter(p => p.found).map(p => p.title).join(", ")));
        if (!family.programs.some(p => p.found)) b.append(el("small", "", w.missing));
        writers.append(b);
      }
      drawOutputs();
      routeObserver = new ResizeObserver(lines);
      for (const node of [diagram, inputs, writers, outputs]) routeObserver.observe(node);
      catalogue.onkeydown = e => { if (e.key === "Escape") { leave(); mapView.focus(); } };
    }
    function closeCatalogue() {
      routeObserver?.disconnect();
      mapView.setAttribute("aria-pressed", false);
      clearPreview();
      catalogue.remove(); catalogue = null;
      offerLinked([]);
      tab.classList.remove("cvBrowsing");
      filesView.setAttribute("aria-pressed", true);
      formatsView.setAttribute("aria-pressed", false);
      chooseFiles.hidden = false; all.hidden = !chosen.size;
    }
    function enter(initial) {
      if (tab.classList.contains("ptActive")) leave();
      if (catalogue?.classList.contains("cvMap")) leave();
      if (running || catalogue || !files.length) return;
      cancelHold?.();
      const paths = targets(files, chosen), file = paths[0];
      const cards = ctx.cards(), thumbnails = new Map();
      const list = el("div", cards ? "cvCards" : "cvNames"), search = el("input", "cvSearch");
      const page = el("div", "cvResult", w.selectFormat), caption = el("strong", "", name(file));
      const mixed = paths.some(path => outside.has(path));
      const save = button(outside.has(file) ? "cvAction" : "cvSave", outside.has(file) ? w.saveProject : !mixed && paths.length > 1 ? w.saveAll.replace("{n}", paths.length) : w.save, saveChosen);
      save.disabled = true;
      search.type = "search";
      search.placeholder = w.search.replace("{count}", formats.length);
      search.setAttribute("aria-label", search.placeholder);
      catalogue = el("div", "cvCatalogue", el("div", "cvBrowse", list, search),
        el("div", "cvInspect", el("div", "cvTools", caption, save), page));
      if (cards) catalogue.classList.add("cvCardView");
      tab.append(catalogue);
      tab.classList.add("cvBrowsing");
      chooseFiles.hidden = all.hidden = true;
      filesView.setAttribute("aria-pressed", false);
      formatsView.setAttribute("aria-pressed", true);
      let selectedFormat, withLinked = false;
      function choose(f, linked = false) {
        if (running) return;
        selectedFormat = f; withLinked = linked;
        offerLinked([]);
        for (const b of list.querySelectorAll("button")) b.setAttribute("aria-pressed", b.dataset.format === f.id);
        caption.textContent = title(f);
        save.disabled = true;
        const tools = catalogue.querySelector(".cvTools");
        tools.querySelector("a")?.remove();
        tools.querySelector(".cvWriter")?.remove();
        if (selectable(f)) tools.insertBefore(writer(f, null, () => choose(f)), save);
        catalogue.classList.add("cvInspecting");
        requestPreview(file, f, page, result => {
          caption.textContent = result.name;
          if (selectable(f)) tools.querySelector(".cvWriter").replaceWith(writer(f, result.engine?.used, () => choose(f)));
          if (outside.has(file)) {
            tools.insertBefore(download(result), save);
            page.append(omissions(file, active.leftOut));
          }
          save.disabled = false;
          offerLinked(active.names, () => choose(f, true));
          if (!cards) return;
          const node = page.firstElementChild;
          if (!node) return;
          const copy = node.cloneNode(true);
          if (node.tagName === "CANVAS") copy.getContext("2d").drawImage(node, 0, 0);
          thumbnails.set(f.id, copy);
          if (thumbnails.size > 8) thumbnails.delete(thumbnails.keys().next().value);
          populate();
        }, linked, () => choose(f, linked));
      }
      function populate() {
        const q = search.value.trim().toLowerCase();
        list.replaceChildren();
        w.groups.forEach((label, index) => {
          const members = formats.filter(f => group(f) === index && [title(f), f.id, "." + f.extension].some(s => s.toLowerCase().includes(q)));
          if (!members.length) return;
          list.append(el("h3", "", label));
          for (const f of members) {
            const b = button("", el("span", "", title(f)), () => choose(f));
            if (cards) {
              const icon = new Image();
              icon.alt = "";
              icon.src = "convert/" + f.id.replace("+", "-plus-").replace(":", "-") + ".svg";
              b.prepend(el("div", "cvThumb", thumbnails.get(f.id) || icon));
            }
            b.dataset.format = f.id;
            b.title = title(f);
            b.setAttribute("aria-pressed", selectedFormat === f);
            if (stars.includes(f.id)) b.classList.add("cvFavourite");
            b.append(el("small", "", "." + f.extension));
            list.append(b);
          }
        });
        if (!list.childElementCount) list.append(el("p", "dim", w.empty));
      }
      async function saveChosen() {
        if (running || !active?.result) return;
        const result = active.result, f = selectedFormat;
        running = true; save.disabled = filesView.disabled = true;
        offerUndo([]);
        try {
          const left = await ctx.unsaved();
          if (left) throw Error(left);
          const saved = await savePrivate(file, f, result, active?.names || []);
          if (!mixed && files.length > 1) {
            closeCatalogue();
            chooseFiles.hidden = bar.inert = true;
            try { await runMany(f, saved); }      // the other files are asked about on their own
            finally { chooseFiles.hidden = bar.inert = false; await ctx.refresh(); }
            return;
          }
          offerUndo([saved.undo]);
          status.replaceChildren("✓ ", link(saved.path), el("span", "cvSaved", " " + w.saved));
          remember(f);
          await ctx.refresh();
        } catch (e) {
          if (e.code === "source_changed" || e.status === 404) {
            status.textContent = w.changed;
            running = false; choose(f, withLinked);
          } else { status.textContent = e.message; save.disabled = false; }
        } finally { running = filesView.disabled = false; }
      }
      search.oninput = populate;
      catalogue.onkeydown = e => {
        if (e.key === "Escape") { e.preventDefault(); leave(); formatsView.focus(); }
        if (e.target === search && e.key === "Enter") list.querySelector("button")?.click();
        if (e.target === search && e.key === "ArrowDown") list.querySelector("button")?.focus();
      };
      populate(); search.focus();
      if (initial) {
        choose(initial);
        list.querySelector("[aria-pressed=true]")?.scrollIntoView({ block: "nearest" });
      }
    }

    function pickFiles() {
      const list = el("div", "cvFiles");
      const d = el("dialog", "cvDialog", el("h2", "", w.pick), list);
      const apply = button("cvAction", w.apply, () => {
        const paths = [...list.querySelectorAll("input:checked")].map(input => input.value);
        d.close();
        if (paths.length) showFiles(paths);
      });
      const paths = new Set([...files, ...ctx.tree().map(n => n.name)]);
      for (const path of paths) {
        if (!choices(ctx.formats, path).length) continue;
        const input = el("input", "");
        input.type = "checkbox"; input.value = path; input.checked = files.includes(path);
        input.onchange = () => { apply.disabled = !list.querySelector("input:checked"); };
        list.append(el("label", "", input, display(path)));
      }
      apply.disabled = !files.length;
      d.append(button("cvAction", w.cancel, () => d.close()), apply);
      d.onclose = () => d.remove();
      tab.append(d); d.showModal();
    }

    function selection() {
      all.hidden = !chosen.size;
      status.textContent = (chosen.size ? w.some : w.many).replace("{n}", chosen.size).replace("{total}", files.length);
      files.forEach(file => items.get(file).querySelector(".cvPaper").setAttribute("aria-pressed", chosen.has(file)));
      const paths = targets(files, chosen);
      order.update(files, paths, items, !beside && !results.size && !paths.some(archive));
      mapView.hidden = order.active();
      formats = common(ctx.formats, paths).filter(f => f.id !== "md" || !paths.some(p => outside.has(p) && !word(p)));
      draw();
    }

    function toggle(index, shift) {
      if (running) return;
      const path = files[index];
      if (shift && anchor !== null) {
        for (let i = Math.min(anchor, index); i <= Math.max(anchor, index); i++) chosen.add(files[i]);
      } else {
        if (chosen.has(path)) chosen.delete(path); else chosen.add(path);
        anchor = index;
      }
      selection();
    }

    function savePrivate(file, f, result, names = []) {
      return make(display(file), f, async ({ output }) => {
        try {
          const receipt = await api.saveResult(result.id, output);
          return { ok: true, outputs: [receipt.file], undo: receipt.undo, linked: names };
        } catch (e) {
          if (e.code === "exists" || e.code === "output_is_source") return { code: e.code };
          throw e;
        }
      });
    }
    let combined = null;
    async function combinedDownload(paths, file, f) {
      clearSaved();
      const run = crypto.randomUUID();
      const chapters = paths.map(p => outside.has(p) ? { upload: outside.get(p).id } : p);
      const answer = await convert({ file, format: f.id, run, chapters });
      if (!answer.ok || !answer.result) throw Error(answer.summary || answer.message || w.failed);
      release(combined);
      combined = answer.result;
      remember(f);
      offerUndo([]);
      const save = button("cvAction", w.saveProject, () => saveOutside(paths[0], { ...answer, format: f }, save));
      status.replaceChildren("✓ ", combined.name);
      if (desktop && paths[0] === file) {
        const receipt = await desktop("save", { upload: outside.get(file).id, result: combined.id, run });
        if (receipt.key) savedLine([receipt], {});
        if (receipt.failed) status.append(" · " + w.cannotSave);
      }
      head.classList.add("cvHasSaved");
      status.append(" ", download(combined), " ", save);
      if (answer.left_out) status.append(omissions(null, answer.left_out));
      showWriter(f, combined.engine);
    }
    function download(result) {
      const a = el("a", "cvSave", w.download);
      a.href = result.zip ? api.resultZip(result.id) : "/api/result?id=" + encodeURIComponent(result.id);
      a.download = result.zip ? result.name.replace(/\.[^.]+$/, ".zip") : result.name;
      return a;
    }
    async function saveOutside(file, answer, save) {
      if (running || building) return;
      running = save.disabled = true;
      try {
        const left = await ctx.unsaved();
        if (left) throw Error(left);
        const saved = await savePrivate(file, answer.format, answer.result);
        offerUndo([...receipts, saved.undo]);
        status.replaceChildren("✓ ", link(saved.path), el("span", "cvSaved", " " + w.saved));
        await ctx.refresh();
      } catch (e) { status.textContent = e.message; save.disabled = false; }
      finally { running = false; }
    }

    function omissions(file, left) {
      const lines = el("div", "cvOmitted");
      for (const [kind, label] of Object.entries(w.omitted)) {
        if (!left?.[kind]?.length) continue;
        const line = el("small", "", label + ": " + left[kind].join(", "));
        line.title = line.textContent;
        lines.append(line);
      }
      if (file && left?.missing?.length && !archive(file)) {
        const zone = el("small", "cvDrop", w.dropPictures);
        zone.ondrop = e => {
          if (!e.dataTransfer.types.includes("Files")) return;
          e.preventDefault(); e.stopPropagation(); take(dropped(e.dataTransfer), file);
        };
        lines.append(zone);
      }
      return lines;
    }
    function paint(file, index) {
      const result = results.get(file), path = result?.ok ? result.path : file;
      const paper = button("cvPaper", "", e => toggle(index, e.shiftKey));
      paper.setAttribute("aria-label", display(file));
      paper.setAttribute("aria-pressed", chosen.has(file));
      const item = items.get(file);
      if (outside.has(file)) {
        paper.append(el("span", "dim", ending(file).toUpperCase()));
        item.replaceChildren(paper, el("div", "cvCaption", name(file)), badge(file));
        if (result?.result) {
          const r = result.result;
          if (r.size <= 2 * 1024 * 1024 && !binary(r.name)) {
            api.resultBytes(r.id, r.files?.[0]).then(bytes => preview(paper, r.name, ctx, null, bytes))
              .catch(() => { paper.textContent = w.noPreview; });
          } else paper.textContent = name(r.name);
          const save = button("cvAction", w.saveProject, () => saveOutside(file, result, save));
          item.append(el("div", "cvActions", download(result.result), save));
        }
        if (result?.gone) item.append(el("small", "cvGone", w.gone));
        if (result?.leftOut) item.append(omissions(file, result.leftOut));
      } else {
        item.replaceChildren(paper, el("div", "cvCaption", result?.ok ? "✓ " : "", link(path)));
        preview(paper, path, ctx, result?.ok && file);
      }
      if (result && !result.ok) {
        const said = el("small", "cvError", result.summary || result.message || w.failed);       // the short sentence; the whole message under the pointer
        said.title = result.message || ""; item.append(said);
      }
      if (result?.ok && result.renamed) item.append(el("small", "dim", w.taken.replace("{name}", name(result.original))));
    }

    function folders() {
      const seen = new Map();
      for (const [file, item] of items) {
        if (outside.has(file)) continue;
        item.querySelector(".cvFolder")?.remove();
        const path = results.get(file)?.ok ? results.get(file).path : file;
        const key = name(path).toLowerCase();
        if (!seen.has(key)) seen.set(key, []);
        seen.get(key).push([path, item]);
      }
      for (const group of seen.values()) if (group.length > 1) {
        for (const [path, item] of group) {
          const folder = path.split("/").slice(0, -1).join("/") || w.root;
          item.append(el("small", "cvFolder", w.from.replace("{folder}", folder)));
        }
      }
    }

    function showFiles(paths, selectedFiles = [], keepOrder = false) {
      clearSaved();
      cancelHold?.(); leave(); views.hidden = false;
      offerUndo([]); showWriter(); offerLinked([]); status.title = "";
      for (const [file, answer] of results) {
        if (outside.has(file) && paths.includes(file)) continue;
        release(answer.result);
        results.delete(file);
      }
      files = paths;
      order.reset(keepOrder); mapView.hidden = false;
      if (!files.length) {
        source = null; views.hidden = false; all.hidden = true;
        items.clear(); results.clear(); chosen.clear(); bar.replaceChildren();
        return tab.choose("", ctx.tree());
      }
      tab.classList.remove("cvAlone");
      formatsView.disabled = mapView.disabled = false;
      source = paths[0]; selected = null; anchor = null;
      items.clear(); chosen.clear();
      for (const file of selectedFiles) chosen.add(file);
      pages.classList.toggle("cvMany", files.length > 1 || outside.has(source));
      all.hidden = true;
      if (files.length === 1 && !outside.has(source)) {
        formats = choices(ctx.formats, source);
        status.replaceChildren(w.one);
        pages.replaceChildren(card(source));
        draw();
        return;
      }
      pages.replaceChildren();
      files.forEach((file, index) => {
        const item = el("div", "cvItem");
        items.set(file, item);
        pages.append(item);
        paint(file, index);
      });
      folders(); selection();
    }

    function remember(f) {
      counts[f.id] = (counts[f.id] || 0) + 1;
      api.store.set("convertCounts", counts);
      selected = f.id;
      draw();
    }

    async function runMany(f, first, linked = false, only = null) {
      const paths = only || targets(files, chosen), without = [], names = [];
      stopping = false;
      stop.hidden = stop.disabled = false;
      stop.textContent = w.stop;
      all.hidden = true;
      pages.inert = true;
      const ids = [], run = Array.from(crypto.getRandomValues(new Uint32Array(4)), n => n.toString(36)).join("-");
      let done = 0, kept = null;
      sayPlaces();
      try {
        const saved = [];
        let failedSave = false;
        clearSaved();
        const build = async request => {
          const answer = await (first && request.file === paths[0] ? first : convert({ ...request, run }));
          const info = outside.get(request.file);
          if (desktop && info && answer.ok && answer.result) {
            const receipt = await desktop("save", { upload: info.id, result: answer.result.id, run });
            if (receipt.key) saved.push(receipt);
            if (receipt.failed) failedSave = true;
          }
          return answer;
        };
        const summary = await batch(paths, f, build, () => stopping, (file, result) => {
          const item = items.get(file);
          item.classList.toggle("cvWorking", !result);
          if (!result) {
            status.textContent = w.progress.replace("{n}", done).replace("{total}", paths.length).replace("{format}", title(f));
            return;
          }
          done++;
          if (result.undo) ids.push(result.undo);
          if (result.linked?.length) { without.push([file, result.undo]); names.push(...result.linked); }
          release(results.get(file)?.result);
          kept = result.kept || kept;
          results.set(file, { ...result, format: f, run });
          paint(file, files.indexOf(file));
          folders();
        }, linked);
        const parts = [summary.remaining ? w.stopped : "", (paths.some(file => outside.has(file)) ? w.madeOutside : w.made).replace("{n}", summary.made)];
        if (summary.failed) parts.push(w.errors.replace("{n}", summary.failed));
        status.textContent = parts.filter(Boolean).join(" · ");
        showWriter(f, results.get(paths[0])?.engine);
        offerUndo(ids);
        savedLine(saved, summary);
        if (failedSave) status.append(" · " + w.cannotSave);
        sayPlaces(kept, run);
        offerLinked(names, () => {
          receipts = without.map(([, id]) => id).filter(Boolean);       // the others keep their results
          include(f, without.map(([file]) => file));
        });
        if (summary.made) remember(f);
      } finally {
        pages.inert = false;
        all.hidden = !chosen.size;
        stop.hidden = true;
      }
    }
    tab.ondragover = e => {
      if (e.dataTransfer.types.includes("Files") || (dragged && !running)) { e.preventDefault(); e.dataTransfer.dropEffect = "copy"; }
    };
    tab.ondrop = e => {
      if (e.dataTransfer.types.includes("Files")) {
        e.preventDefault(); importFiles(e.dataTransfer); return;
      }
      if (!dragged || running || e.dataTransfer.getData("application/x-colophon-project") !== dragged) return;
      e.preventDefault();
      if (!files.includes(dragged)) showFiles([...files, dragged]);
      dragged = null;
    };
    views.hidden = false;
    tab.pausePreview = () => {
      cancelHold?.();
      if (waiting || building) leave();
    };
    tab.dispose = () => {
      table?.dispose();

      clearSaved();
      release(combined); combined = null;
      for (const answer of results.values()) release(answer.result);
      routeObserver?.disconnect(); stopping = true; cancelHold?.(); clearPreview(); observer?.disconnect(); tab.remove();
    };
    const restored = beside ? Promise.resolve() : api.outside().then(answer => {
      if (answer.files?.length) {
        const held = answer.files.map(register);
        showFiles([...new Set([...files, ...held])], held);
      }
    }).catch(e => { status.textContent = e.message; });
    // Files of the right-click menu may come at any moment. A list that is being converted, saved or looked at is not drawn anew under it.
    let arriving = Promise.resolve();
    tab.takeDrop = async input => { await restored; await take(input); };
    tab.pdfTable = pdfTable;
    tab.acceptOutside = ids => arriving = arriving.then(() => takeIn(ids)).catch(e => { status.textContent = e.message; });
    async function takeIn(ids) {
      await restored;
      while ((running || building) && tab.isConnected) await new Promise(done => setTimeout(done, 100));
      if (ids.length && ids.every(i => i.upload)) {
        pdfTable();
        await table.add(ids);
        return;
      }
      const answer = await api.outside();
      const added = answer.files.filter(item => ids.includes(item.id)).map(register);
      if (added.length) showFiles([...new Set([...files, ...added])], added);
    }
    tab.choose = (path, tree) => {
      if (running) return;
      if (beside) {
        files = [source = path];
        formats = choices(ctx.formats, path);
        selected = beside.state.last?.format.id;
        tab.ondragover = tab.ondrop = null;
        showBeside(); draw();
        return;
      }
      if (choices(ctx.formats, path).length) return showFiles([path, ...outside.keys()], outside.size ? [path] : []);
      if (source) return;
      if (ctx.alone) {
        tab.classList.add("cvAlone");
        views.hidden = false;
        formatsView.disabled = mapView.disabled = true;
        status.replaceChildren();
        pages.classList.remove("cvMany");
        pages.replaceChildren(el("div", "cvEmpty", el("strong", "", w.empty), el("span", "", w.kinds),
          button("cvAction", w.chooseFiles, () => picker.click())));
        const samples = ["pdf", "md", "txt", "html"].map(id => ctx.formats.find(f => f.id === id)).filter(Boolean);
        bar.replaceChildren(...samples.map(f => {
          const icon = new Image();
          icon.alt = ""; icon.src = "convert/" + f.id + ".svg";
          return el("div", "cvFormat", icon, title(f));
        }), el("div", "cvFormat", el("span", "cvGrid", ...Array.from({ length: 9 }, () => el("i", ""))), w.more));
        return;
      }
      status.replaceChildren(w.pick);
      pages.replaceChildren(el("div", "cvPick", ...tree.filter(n => choices(ctx.formats, n.name).length)
        .map(n => button("cvName", n.name, () => showFiles([n.name, ...outside.keys()])))));
    };
    return tab;
  }
  // Capture before the editor can insert a file as text. Convert has more specific
  // targets of its own, including missing pictures and whole directories.
  function drops(words, receive) {
    const hint = document.createElement("div");
    hint.className = "fileDropHint";
    hint.hidden = true;
    hint.setAttribute("role", "status");
    const clear = () => { hint.hidden = true; };
    const over = e => {
      if (!e.dataTransfer?.types.includes("Files")) return;
      if (e.target.closest?.(".convertTab:not(#convertView)")) return clear();
      e.preventDefault(); e.stopPropagation();
      e.dataTransfer.dropEffect = "copy";
      const items = Array.from(e.dataTransfer.items).filter(item => item.kind === "file");
      const pdf = items.length === 1 && items[0].type === "application/pdf";
      const label = pdf ? words.dropPdf : items.length > 1 ? words.dropMany : words.drop;
      if (hint.textContent !== label) hint.textContent = label;
      hint.classList.toggle("pdf", pdf);
      if (hint.hidden) {
        const top = document.querySelector("#topbar")?.getBoundingClientRect().bottom || 0;
        hint.style.setProperty("--drop-top", Math.ceil(top) + "px");
      }
      if (!hint.isConnected) document.body.append(hint);
      hint.hidden = false;
    };
    window.addEventListener("dragenter", over, true);
    window.addEventListener("dragover", over, true);
    window.addEventListener("dragleave", e => { if (!e.relatedTarget) clear(); }, true);
    window.addEventListener("dragend", clear, true);
    window.addEventListener("blur", clear);
    window.addEventListener("drop", e => {
      clear();
      const data = e.dataTransfer;
      if (!data?.types.includes("Files") || e.target.closest?.(".convertTab:not(#convertView)")) return;
      e.preventDefault(); e.stopPropagation();
      const files = Array.from(data.files);
      if (files.length && window.__colophonHost?.dropFiles && !Array.from(data.items).some(i => i.webkitGetAsEntry?.()?.isDirectory))
        window.__colophonHost.dropFiles(files);
      else if (receive) receive(dropped(data));
    }, true);
  }
  const readerTable = ctx => AppTrays.panel({ ...ctx, reader: true }, el, button);
  const api = { drops, panel, readerTable, binary, choices, common, row, make, draggable, batch, targets };
  if (typeof module !== "undefined") module.exports = api;
  else root.AppConvert = api;
})(globalThis);
