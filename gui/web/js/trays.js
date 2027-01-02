// A tray is one output. Editing rearranges references, never the input PDFs.
(function (root) {
  "use strict";
  function table() {
    const selected = new Set(), history = [], baseline = new Set();
    const chapters = new WeakMap();
    let anchor, sequence = 0;
    function parts(row, mode, value) {
      const starts = [];
      if (mode === "ranges") {
        // Ranges partition the entire tray. Never silently discard a gap.
        let next = 1;
        for (const part of value.split(",")) {
          const match = part.trim().match(/^(\d+)(?:\s*[-–]\s*(\d+))?$/);
          if (!match || Number(match[1]) !== next) throw new RangeError();
          const last = Number(match[2] || match[1]);
          if (last < next || last > row.length) throw new RangeError();
          starts.push(next - 1);
          next = last + 1;
        }
        if (next !== row.length + 1) throw new RangeError();
      } else if (mode === "every") {
        if (!Number.isSafeInteger(value) || value < 1) throw new RangeError();
        for (let i = 0; i < row.length; i += value) starts.push(i);
      } else if (mode === "chapters") {
        row.forEach((p, i) => { if (!i || value(p)) starts.push(i); });
      } else throw new RangeError();
      if (starts.length < 2) return [row];
      return starts.map((start, i) => {
        const part = row.slice(start, starts[i + 1]);
        if (mode === "chapters") chapters.set(part, value(row[start]) || "start");
        return part;
      });
    }
    const key = row => JSON.stringify(row.map(p => [p.id, p.turn, p.numbers, p.label, p.hide, p.attachmentId, p.geometry, p.mark?.id, p.letter?.id]));
    function roman(n) {
      let text = "";
      for (const [value, digit] of [[1000,"m"],[900,"cm"],[500,"d"],[400,"cd"],[100,"c"],[90,"xc"],
        [50,"l"],[40,"xl"],[10,"x"],[9,"ix"],[5,"v"],[4,"iv"],[1,"i"]]) {
        while (n >= value) { text += digit; n -= value; }
      }
      return text;
    }
    function applyToTrays(transform) {
      const group = new Set(t.affected());
      change(t.trays.map(row => {
        if (!group.has(row)) return row;
        const next = row.map(transform);
        if (chapters.has(row)) chapters.set(next, chapters.get(row));
        return next;
      }));
    }
    const pages = () => t.trays.flat();
    const chosen = p => selected.has(p.id);
    const clear = () => { selected.clear(); anchor = null; };
    function change(rows) {
      rows = rows.filter(row => row.length);
      if (rows.map(key).join("|") === t.trays.map(key).join("|")) return;
      history.push(t.trays);
      const byPages = new Map(t.trays.map(row => [key(row), row]));
      t.trays = rows.map(row => byPages.get(key(row)) || row);
      clear();
    }
    const t = {
      trays: [], selected, chosen, clear, pages,
      get canUndo() { return !!history.length; },
      add(file, count) {
        const row = Array.from({ length: count }, (_, index) => ({ id: ++sequence, file, index, turn: 0 }));
        baseline.add(key(row));
        t.trays = [...t.trays, row];
        // Adding a file must not make Undo remove it with the last edit.
        for (let i = 0; i < history.length; i++) history[i] = [...history[i], row];
      },
      select(page, event = {}) {
        const all = pages();
        if (event.shiftKey && anchor) {
          const a = all.indexOf(anchor), b = all.indexOf(page);
          selected.clear();
          for (const p of all.slice(Math.min(a, b), Math.max(a, b) + 1)) selected.add(p.id);
          return;
        }
        if (!event.ctrlKey && !event.metaKey) selected.clear();
        if (chosen(page)) selected.delete(page.id); else selected.add(page.id);
        anchor = page;
      },
      turn(degrees = 90) { change(t.trays.map(row => row.map(p => chosen(p) ? { ...p, turn: (p.turn + degrees + 360) % 360 } : p))); },
      only(index) {
        const page = pages()[index];
        change([[page]]);
        t.reopen(t.trays[0]);
      },
      insert(index) {
        const [original, extra] = t.trays;
        t.trays = [original];
        change([[...original.slice(0, index), ...extra, ...original.slice(index)]]);
      },
      remove() { change(t.trays.map(row => row.filter(p => !chosen(p)))); },
      cut(i, at) {
        const rows = t.trays.slice(), row = rows[i];
        rows.splice(i, 1, row.slice(0, at), row.slice(at));
        change(rows);
      },
      join(i) {
        const rows = t.trays.slice();
        rows.splice(i, 2, [...rows[i], ...rows[i + 1]]);
        change(rows);
      },
      affected() { return t.trays.filter(row => !selected.size || row.some(chosen)); },
      chapter: row => chapters.get(row),
      split(mode, value) {
        const group = new Set(t.affected());
        change(t.trays.flatMap(row => group.has(row) ? parts(row, mode, value) : [row]));
      },
      merge() {
        const group = t.affected();
        if (group.length < 2) return;
        change(t.trays.map(row => row === group[0] ? group.flat() : group.includes(row) ? [] : row));
      },
      move(i, at) {
        const moving = pages().filter(chosen);
        change(t.trays.map((row, j) => {
          const rest = row.filter(p => !chosen(p));
          if (i === j) rest.splice(row.slice(0, at).filter(p => !chosen(p)).length, 0, ...moving);
          return rest;
        }));
      },
      attachments(row) {
        const files = new Map();
        for (const p of row) for (const [name, data] of Object.entries(p.files || {})) {
          let leaf = name, i = 2;
          while (files.has(leaf)) leaf = i++ + "-" + name;
          files.set(leaf, data);
        }
        return Object.fromEntries(files);
      },
      attach(files) {
        applyToTrays((p, i) => i ? p : {
          ...p, files: t.attachments([p, { files }]), attachmentId: ++sequence
        });
      },
      number(numbers) { applyToTrays(p => ({ ...p, numbers })); },
      numbering(row, conflict) {
        const first = row.find(p => p.numbers)?.numbers;
        if (conflict && first) {
          const value = JSON.stringify(first);
          if (row.some(p => p.numbers && p.numbers !== first && JSON.stringify(p.numbers) !== value)) {
            throw Error(conflict);
          }
        }
        return first;
      },
      labels(front, prefix) {
        applyToTrays((p, i) => ({ ...p, label: i < front ? roman(i + 1) : prefix + (i - front + 1) }));
      },
      layer(kind, art) { applyToTrays(p => ({ ...p, [kind]: art })); },
      geometry(updates) {
        applyToTrays(p => updates.has(p.id) ? { ...p, geometry: { ...p.geometry, ...updates.get(p.id) } } : p);
      },
      hide() { applyToTrays(p => ({ ...p, hide: true })); },
      blank() {
        change(t.trays.map(row => {
          const at = row.findLastIndex(chosen);
          if (at < 0) return row;
          const blank = { ...row[at], blank: true, id: ++sequence, files: undefined, attachmentId: undefined };
          return [...row.slice(0, at + 1), blank, ...row.slice(at + 1)];
        }));
      },
      copy() {
        change(t.trays.map(row => {
          const copies = row.filter(chosen).map(p => ({ ...p, id: ++sequence, files: undefined, attachmentId: undefined }));
          if (!copies.length) return row;
          const at = row.findLastIndex(chosen) + 1;
          return [...row.slice(0, at), ...copies, ...row.slice(at)];
        }));
      },
      reverse() {
        const picked = pages().filter(chosen);
        change(t.trays.map(row => row.map(p => chosen(p) ? picked.pop() : p)));
      },
      canInterleave() {
        const group = t.affected();
        return group.length === 2 && [0, 1].includes(group[0].length - group[1].length);
      },
      interleave(inOrder = false) {
        if (!t.canInterleave()) return;
        const [fronts, backs] = t.affected();
        const back = inOrder ? backs : [...backs].reverse();
        const joined = fronts.flatMap((p, i) => back[i] ? [p, back[i]] : [p]);
        change(t.trays.map(row => row === fronts ? joined : row === backs ? [] : row));
      },
      extract() {
        const rows = t.trays.map(row => row.filter(p => !chosen(p)));
        rows.splice(t.trays.findIndex(row => row.some(chosen)) + 1, 0, pages().filter(chosen));
        change(rows);
      },
      undo() {
        if (!history.length) return false;
        t.trays = history.pop(); clear(); return true;
      },
      reopen: row => baseline.delete(key(row)),
      changed: row => !baseline.has(key(row)),
      changes: () => t.trays.filter(t.changed).map(row => row.map(p => [p.file, p.blank ? { blank: p.index } : p.index, p.turn])),
      saved() {
        history.length = 0; clear(); baseline.clear();
        for (const row of t.trays) baseline.add(key(row));
      }
    };
    return t;
  }
  function panel(ctx, el, button) {
    const host = ctx.reader ? null : window.__colophonHost, desktop = host?.desktop;
    const model = table(), { api, words: w } = ctx, words = w.trays;
    const docs = new Map(), links = new Map(), uploads = [];
    const stage = el("div", "ptStage"), tools = el("div", "ptTools");
    const note = el("span", "ptNote"), pick = el("input", "");
    const undo = button("cvAction", w.undo, back), save = button("cvSave", "", write);
    const choose = button("cvAction", w.chooseFiles, () => pick.click());
    const project = button("cvAction", w.projectFiles, fromProject);
    const header = el("div", "ptHead", note, undo, save, choose, project, pick);
    if (ctx.reader) project.remove();
    const view = el("section", "ptTable", header, stage, tools);
    const reveal = button("cvAction", w.showFolder, () => desktop("show", { key: desktopFiles.at(-1).key }));
    reveal.hidden = true;
    header.insertBefore(reveal, undo);
    let receipts = [], desktopFiles = [], busy = false, moving = null, disposed = false;
    note.setAttribute("role", "status");
    pick.type = "file"; pick.accept = ".pdf"; pick.multiple = pick.hidden = true;
    pick.onchange = () => {
      const items = Array.from(pick.files);
      if (host?.convertSelection) host.convertSelection(items); else view.add(items);
      pick.value = "";
    };
    function message(text) { note.textContent = note.title = text; }
    function control(label, icon, action) {
      const b = button("", label, () => { action(); draw(); });
      const mark = el("i", "", icon);
      mark.setAttribute("aria-hidden", "true");
      b.prepend(mark);
      return b;
    }
    const merge = control(words.merge, "⇥⇤", model.merge);
    const expanded = new WeakSet();
    const options = splitOptions({ model, docs, tools, words, draw, button, el, save, message });
    const split = button("ptSplit", words.split, options.open);
    const scissors = el("i", "", "✂");
    scissors.setAttribute("aria-hidden", "true");
    split.prepend(scissors);
    stage.addEventListener("click", options.finish, true);
    stage.addEventListener("dragstart", options.finish, true);
    stage.addEventListener("keydown", options.finish, true);
    const turn = control(words.turn, "↻", model.turn);
    const remove = control(words.out, "−", model.remove);
    const own = control(words.own, "↗", model.extract);
    const more = button("ptMoreButton", words.more, showMore);
    const grid = el("i", "", "⠿");
    grid.setAttribute("aria-hidden", "true");
    more.prepend(grid);
    const caption = el("small", "");
    tools.append(el("div", "", el("small", "", words.all), merge, split), el("div", "", caption, turn, remove, own), more);
    let joined;
    const ordered = button("cvAction", words.ordered, () => {
      if (model.trays !== joined.rows) return;
      model.undo();
      for (const id of joined.ids) model.selected.add(id);
      model.interleave(true);
      draw();
    });
    header.insertBefore(ordered, undo);
    function showMore() {
      const dialog = el("dialog", "ptMore"), search = el("input", "");
      search.placeholder = words.find;
      search.setAttribute("aria-label", words.find);
      dialog.setAttribute("aria-label", words.more);
      dialog.append(search);
      const list = [];
      function group(label, items) {
        const section = el("section", "", el("small", "", label));
        for (const [title, symbol, action, enabled] of items) {
          if (!enabled) continue;
          const b = button("", title, () => {
            dialog.close();
            if (action === options.open) { options.open(); return; }
            action();
            draw();
          });
          const icon = el("i", "", symbol);
          icon.setAttribute("aria-hidden", "true");
          b.prepend(icon);
          list.push({ b, title });
          section.append(b);
        }
        if (section.childElementCount > 1) dialog.append(section);
      }
      const count = model.selected.size;
      group(words.chosen, [
        [words.right, "↻", () => model.turn(), count],
        [words.left, "↺", () => model.turn(-90), count],
        [words.out, "−", model.remove, count],
        [words.own, "↗", model.extract, count],
        [words.copy, "⧉", model.copy, count],
        [words.blank, "□", model.blank, count],
        [words.reverse, "⇅", model.reverse, count > 1],
        [words.size, "↕", () => trayGeometry(false, details), count],
        [words.crop, "⌗", () => trayGeometry(true, details), count]
      ]);
      group(words.all, [
        [words.merge, "⇥⇤", model.merge, !merge.disabled],
        [words.split, "✂", options.open, !split.disabled],
        [words.interleave, "⇵", () => {
          const ids = [...model.selected];
          model.interleave();
          joined = { rows: model.trays, ids };
        }, model.canInterleave()]
      ]);
      const details = { view, model, docs, words, el, button, draw, cancel: w.cancel, cropPixels: ctx.cropPixels?.() };
      group(words.everyPage, [
        [words.numbering.title, "#", () => trayNumbers(details), model.trays.length],
        [words.mark, "W", () => trayLayer("mark", details), model.trays.length],
        [words.letter, "▤", () => trayLayer("letter", details), model.trays.length]
      ]);
      group(words.inside, [
        [words.labels, "i", () => trayDetails(false, details), model.trays.length],
        [words.attach, "⌕", () => trayAttachments(details), model.trays.length],
        [words.details, "ⓘ", () => trayDetails(true, details), model.trays.length]
      ]);
      wholePdfMenu({ dialog, list, view, el, button, model, docs, ctx, words: words.whole, run: runWhole });

      search.oninput = () => {
        for (const { b, title } of list) b.hidden = !title.toLowerCase().includes(search.value.trim().toLowerCase());
      };
      search.onkeydown = e => {
        const first = list.find(item => !item.b.hidden && !item.b.disabled)?.b;
        if (e.key === "Enter") { e.preventDefault(); first?.click(); }
        if (e.key === "ArrowDown") first?.focus();
      };
      dialog.onclose = () => dialog.remove();
      dialog.onclick = e => { if (e.target === dialog) dialog.close(); };
      view.append(dialog);
      dialog.showModal();
      search.focus();
    }
    const name = file => docs.get(file).name;
    const label = row => row.length === 1 ? words.one : words.pages.replace("{n}", row.length);
    function update() {
      if (model.selected.size) message(words.selected.replace("{n}", model.selected.size).replace("{pages}", model.pages().length));
      else if (note.dataset.selected) message(words.count.replace("{n}", model.trays.length).replace("{pages}", model.pages().length));
      note.dataset.selected = model.selected.size ? "yes" : "";
      const count = model.changes().length;
      save.hidden = !count;
      save.textContent = count === 1 ? words.saveOne : words.save.replace("{n}", count);
      undo.hidden = !model.canUndo && !receipts.length && !desktopFiles.length;
      reveal.hidden = !desktopFiles.length;
      split.disabled = !model.affected().some(row => row.length > 1);
      merge.disabled = model.affected().length < 2;

      ordered.hidden = joined?.rows !== model.trays || !model.canUndo;
      caption.textContent = model.selected.size ? words.chosen : words.choose;
      turn.disabled = remove.disabled = own.disabled = !model.selected.size;
      for (const b of stage.querySelectorAll(".ptPage")) b.setAttribute("aria-pressed", model.selected.has(+b.dataset.id));
    }
    function step(action, id) {
      action(); draw();
      if (id) stage.querySelector('[data-id="' + id + '"]')?.focus();
    }
    function key(e, p, i, j) {
      if (e.key === "Escape") { model.clear(); update(); return; }
      const delta = { ArrowRight: 1, ArrowLeft: -1, ArrowDown: 1, ArrowUp: -1 }[e.key];
      if (!delta) return;
      e.preventDefault(); e.stopPropagation();
      const all = model.pages(), target = all[all.indexOf(p) + delta];
      if (!e.altKey) {
        if (target) {
          if (e.shiftKey) { if (!model.selected.size) model.select(p); model.select(target, e); update(); }
          const row = model.trays.find(r => r.includes(target));
          if (!stage.querySelector('[data-id="' + target.id + '"]')) {
            expanded.add(row);
            draw();
          }
          stage.querySelector('[data-id="' + target.id + '"]')?.focus();
        }
        return;
      }
      if (!model.chosen(p)) model.select(p);
      const row = model.trays[i];
      if (e.key === "ArrowUp" || e.key === "ArrowDown") {
        const other = model.trays[i + delta];
        if (other) step(() => model.move(i + delta, Math.min(j, other.length)), p.id);
      } else {
        let to = j;
        while (row[to] && model.chosen(row[to])) to += delta;
        if (row[to]) step(() => model.move(i, to + (delta > 0 ? 1 : 0)), p.id);
      }
    }
    const visible = new IntersectionObserver(entries => {
      for (const entry of entries) {
        const paper = entry.target;
        paper.visible = entry.isIntersecting;
        if (entry.isIntersecting) paper.preview();
        else paper.replaceChildren();
      }
    }, { root: stage, rootMargin: "300px" });
    function leaf(p, i, j) {
      const b = button("ptPage", p.label || String(j + 1), event => { model.select(p, event); update(); });
      b.dataset.id = p.id;
      b.title = words.move;
      b.setAttribute("aria-label", p.blank ? words.blank : name(p.file) + ", " + (p.label || p.index + 1));
      b.onkeydown = e => key(e, p, i, j);
      b.draggable = true;
      b.ondragstart = e => {
        if (!model.chosen(p)) model.select(p);
        update(); moving = p;
        e.dataTransfer.setData("application/x-colophon-page", String(p.id));
        e.dataTransfer.effectAllowed = "move";
        stage.classList.add("ptMoving");
      };
      const after = e => e.clientX > b.getBoundingClientRect().left + b.offsetWidth / 2;
      b.ondragover = e => {
        if (!moving) return;
        e.preventDefault(); e.dataTransfer.dropEffect = "move";
        b.dataset.insert = after(e) ? "after" : "before";
      };
      b.ondragleave = () => { delete b.dataset.insert; };
      b.ondragend = () => { moving = null; stage.classList.remove("ptMoving"); };
      b.ondrop = e => {
        if (!moving) return;
        e.preventDefault(); e.stopPropagation();
        model.move(i, j + Number(after(e))); b.ondragend(); draw();
      };
      b.prepend(thumbnail(p, model.trays[i], j));
      return b;
    }
    function thumbnail(p, row, index) {
      const paper = el("span", "ptPaper");
      const numbering = model.numbering(row);
      if (numbering && (index || !numbering.skip)) {
        paper.dataset.number = trayNumberText(numbering, index, row.length);
        paper.title = paper.dataset.number;
      }
      if (p.letter) paper.dataset.letter = "true";
      if (p.mark) paper.dataset.mark = "true";
      if (p.geometry?.paper) paper.dataset.paper = p.geometry.paper;
      if (p.geometry?.crop) paper.dataset.cropped = "true";
      const doc = docs.get(p.file);
      const render = async () => {
        const page = await doc.pdf.getPage(p.index + 1);
        const opts = { rotation: (page.rotate + p.turn) % 360 };
        const bounds = page.getViewport({ ...opts, scale: 1 });
        const viewport = page.getViewport({ ...opts, scale: 340 / Math.max(bounds.width, bounds.height) });
        if (p.blank && !p.mark && !p.letter && !paper.dataset.number) {
          const sheet = el("span", "ptBlank");
          const size = p.geometry?.paper;
          sheet.style.aspectRatio = size ? trayPaper[size].join("/") : viewport.width + "/" + viewport.height;
          return sheet;
        }
        const canvas = el("canvas", "");
        canvas.width = viewport.width; canvas.height = viewport.height;
        if (!p.blank) await page.render({ canvasContext: canvas.getContext("2d"), viewport, background: "rgba(0,0,0,0)" }).promise;
        const result = layerPreview(trayPreview(canvas, p.geometry, opts.rotation), p);
        if (paper.dataset.number) {
          drawTrayNumber(result, numbering, paper.dataset.number, bounds, p.geometry, opts.rotation);
        }
        return result;
      };
      paper.preview = async () => {
        try {
          const canvas = await render();
          if (paper.visible && paper.isConnected) paper.replaceChildren(canvas);
        } catch { paper.textContent = w.noPreview; }
      };
      visible.observe(paper);
      return paper;
    }
    function draw() {
      visible.disconnect();
      stage.replaceChildren();
      message(words.count.replace("{n}", model.trays.length).replace("{pages}", model.pages().length));
      if (!model.trays.length) stage.append(el("div", "ptEmpty", el("strong", "", words.drop),
        button("cvAction", w.chooseFiles, () => pick.click())));
      const numbers = new Map();
      model.trays.forEach((row, i) => {
        const title = el("div", "ptTitle");
        const result = links.get(row);
        if (result?.key) {
          title.append(button("cvName", result.name, () => desktop("open", { key: result.key })));
        } else if (result?.id) {
          const a = el("a", "cvName", result.name);
          a.href = api.trayDownload(result.id); a.download = result.name; title.append(a);
        } else if (result) title.append(button("cvName", result, () => ctx.open(result)));
        else {
          const file = row[0].file, chapter = model.chapter(row);
          let label = name(file);
          if (chapter) {
            numbers.set(file, (numbers.get(file) || 0) + 1);
            const slug = chapter.toLowerCase().replace(/[^\p{L}\p{N}]+/gu, "-").replace(/^-|-$/g, "");
            label = numbers.get(file) + "-" + (Array.from(slug).slice(0, 48).join("").replace(/-$/, "") || "chapter") + ".pdf";
          }
          title.append(el("strong", "", label));
        }
        title.append(el("small", "", label(row)));
        const names = Object.keys(model.attachments(row));
        if (names.length) title.append(el("small", "ptNames", names.join(", ")));
        if (row.some(p => p.hide)) title.append(el("small", "", words.hidden));
        if (result) title.append(el("small", "ptSaved", words.saved));
        const strip = el("div", "ptStrip");
        const tray = el("div", "ptTray", title, strip);
        if (i) {
          const join = button("ptJoin", "⇥⇤", () => step(() => model.join(i - 1)));
          join.title = words.join; join.setAttribute("aria-label", words.join);
          tray.prepend(join);
        }
        const limit = ctx.foldAfter?.() ?? 12;
        const folded = limit > 0 && row.length > Math.max(5, limit) && !expanded.has(row);
        row.forEach((p, j) => {
          if (folded && j >= 3 && j < row.length - 1) {
            if (j === 3) {
              const label = words.fold.replace("{start}", "4").replace("{end}", row.length - 1);
              const fold = button("ptFold", "", () => step(() => expanded.add(row), p.id));
              fold.append(thumbnail(p, row, j), el("span", "ptMiddle", label), el("span", "", words.pages.replace("{n}", row.length - 4)));
              strip.append(fold);
            }
            return;
          }
          const slot = el("div", "ptSlot", leaf(p, i, j));
          if (j) {
            const cut = button("ptCut", "✂", () => step(() => model.cut(i, j)));
            cut.title = words.cut; cut.setAttribute("aria-label", words.cut);
            slot.append(cut);
          }
          strip.append(slot);
        });
        stage.append(tray);
      });
      update();
    }
    async function locked(task) {
      if (busy) return;
      busy = view.inert = true;
      try { await task(); }
      catch (e) { message(e.message); }
      finally { busy = view.inert = false; }
    }
    view.add = inputs => locked(async () => {
      options.finish();
      const pdf = await AppPdf.load();
      const failed = [];
      for (const input of inputs) {
        const local = typeof input === "string";
        const title = local ? input.split("/").pop() : input.name;
        try {
          const url = local ? await api.rawUrl(input) : input.upload ? api.traySource(input.upload) : null;
          const task = pdf.getDocument(url ? { url, isEvalSupported: false } : { data: await input.arrayBuffer(), isEvalSupported: false });
          const loaded = await task.promise;
          if (disposed) { await task.destroy(); return; }
          const file = local ? input : { upload: input.upload || (await api.takeTray(input)).id };
          if (!local) uploads.push(file.upload);
          const chapters = await trayChapters(loaded).catch(() => new Map());
          docs.set(file, { name: title, pdf: loaded, task, chapters });
          model.add(file, loaded.numPages);
        } catch { failed.push(title); }
      }
      draw();
      if (failed.length) message(words.failed + " " + failed.join(", "));
    });
    view.arrange = async (path, action, index, extra) => {
      await view.add(extra instanceof File ? [path, extra] : [path]);
      if (!model.trays[0] || model.trays[0][0].file !== path) return;
      if (action === "insert") {
        if (model.trays.length !== 2) return;
        model.insert(index);
      } else if (action === "only") model.only(index);
      else if (action !== "open") {
        model.select(model.pages()[index]);
        if (action === "remove") model.remove();
        if (action === "move") model.move(0, extra);
        if (action === "right" || action === "left") model.turn(action === "right" ? 90 : -90);
      }
      draw();
    };
    function fromProject() {
      const d = el("dialog", "cvDialog"), list = el("div", "cvFiles");
      for (const item of ctx.tree().filter(n => /\.pdf$/i.test(n.name))) {
        const check = el("input", ""); check.type = "checkbox"; check.value = item.name;
        list.append(el("label", "", check, item.name));
      }
      if (!list.childElementCount) list.textContent = words.noFiles;
      d.append(list, button("cvAction", w.cancel, () => d.close()), button("cvSave", words.add, () => {
        const names = Array.from(list.querySelectorAll(":checked"), c => c.value);
        d.close(); if (names.length) view.add(names);
      }));
      d.onclose = () => d.remove();
      view.append(d); d.showModal();
    }
    const wholeResult = el("span", "ptWholeResult");
    const wholeKeys = new Set();
    header.insertBefore(wholeResult, undo);
    function runWhole(request) {
      return locked(async () => {
        if (request.source instanceof File) {
          const id = (await api.takeTray(request.source)).id;
          uploads.push(id);
          request.source = { upload: id };
        }
        const done = await api.trays(request);
        if (disposed) return;
        let item = done.downloads?.[0];
        if (desktop && item?.upload) {
          const saved = await desktop("save", { upload: item.upload, result: item.id, run: crypto.randomUUID() });
          if (saved.key) {
            item = saved;
            wholeKeys.add(item.key);
            desktopFiles = [item];
          }
        }
        if (item?.key) {
          wholeResult.replaceChildren(button("cvName", item.name, () => desktop("open", { key: item.key })));
        } else if (item) {
          const link = el("a", "cvName", item.name);
          link.href = api.trayDownload(item.id);
          link.download = item.name;
          wholeResult.replaceChildren(link);
        } else {
          const path = done.outputs[0];
          receipts = done.undo;
          desktopFiles = [];
          wholeResult.replaceChildren(button("cvName", path, () => ctx.open(path)));
        }
        update();
        message(item && !item.key ? words.download : words.beside);
        await ctx.refresh();
      });
    }
    function write() {
      return locked(async () => {
        const changed = model.trays.filter(model.changed), trays = model.changes();
        options.finish();
        const chapters = changed.map(row => model.chapter(row) ?? null);
        const optionsByTray = changed.map(row => ({
          numbers: model.numbering(row, words.numbering.conflict),
          layers: layerPayload(row, words), geometry: row.map(p => p.geometry || {}),
          labels: row.map(p => p.label || null), hide: row.some(p => p.hide), attachments: model.attachments(row)
        }));
        const request = { trays, chapters, options: optionsByTray };
        const plan = await api.trays(request);
        if (plan.warnings.length && !window.confirm(plan.warnings.map(key => words[key]).join("\n"))) return;
        const done = await api.trays({ ...request, save: true, checked: plan.checked });
        desktopFiles = [];
        const saved = done.downloads || done.outputs;
        const run = crypto.randomUUID();
        for (const [index, item] of saved.entries()) {
          if (!desktop || !item.upload) continue;
          const result = await desktop("save", { upload: item.upload, result: item.id, run });
          if (result.key) {
            desktopFiles.push(result);
            saved[index] = result;
          }
        }
        changed.forEach((row, i) => links.set(row, saved[i]));
        receipts = done.undo;
        joined = null; model.saved(); draw();
        message(desktopFiles.some(r => r.fallback) ? w.usedDownloads :
          desktopFiles.length === saved.length ? w.savedIn.replace("{folder}", desktopFiles.at(-1).folder) :
          done.downloads ? words.download : words.beside);
        await ctx.refresh();
      });
    }
    function back() {
      options.finish();
      if (model.undo()) { draw(); return; }
      return locked(async () => {
        const outcome = receipts.length ? await api.undoExports(receipts) : { moved: [], left: [] };
        for (const item of desktopFiles) {
          if ((await desktop("undo", { key: item.key })).moved) outcome.moved.push(item);
          else outcome.left.push({ file: item.name, why: "changed" });
        }
        desktopFiles = [];
        for (const [row, path] of links) if (outcome.moved.includes(path)) {
          model.reopen(row);
          links.delete(row);
        }
        wholeResult.replaceChildren();
        receipts = [];
        draw();
        message([w.undone.replace("{n}", outcome.moved.length),
          ...outcome.left.map(item => item.file + " — " + (w.reasons[item.why] || w.left))].join(" · "));
        await ctx.refresh();
      });
    }
    view.dispose = () => {
      visible.disconnect();
      disposed = true;
      for (const doc of docs.values()) doc.task.destroy().catch(() => {});
      for (const key of wholeKeys) desktop("release", { key });
      for (const result of links.values()) if (result.key) desktop("release", { key: result.key });
      for (const id of uploads) {
        desktop?.("forget", { upload: id });
        api.dropOutside(id).catch(() => {});
      }
    };
    draw();
    return view;
  }
  const api = { table, panel };
  if (typeof module !== "undefined") module.exports = api;
  else root.AppTrays = api;
})(globalThis);
