// Actions on a Word document in Studio. Only the server chooses whether a name is free.
window.AppWord = (() => {
  function create({ S, api, el, toast, convert, busy, logLine, openFile, dropTab, isDirty, unsaved, refresh, own }) {
    const w = S.words.front, c = S.words.convert, copies = new Map();
    const button = (title, run, style = "btn") => el("button", { type: "button", className: style, textContent: title,
      onclick: () => Promise.resolve().then(run).catch(e => toast(e.message)) });
    const name = path => path.split("/").pop();
    const noticeBox = document.getElementById("wordNotice");

    async function undo(path, record) {
      const f = S.files[path];
      if (S.building) return toast(c.busy);
      if (f && (f.view ? f.pdf?.dirty() : isDirty(f) || f.ahead || f.unsaved || f.lost || f.conflict)) return toast(w.changed);
      if (S.mdz?.refuse()) return;
      // Stop edits between the last check and the server's identity check.
      const pane = document.getElementById("editorPane");
      pane.inert = true;
      try {
        const { moved, left } = await api.undoExports([record.undo]);
        if (moved.includes(path)) {
          copies.delete(path);
          f?.pdf?.close();
          if (f) dropTab(path);
          S.mdz?.touched();
          await refresh();
          if (S.cur !== record.source) await openFile(record.source);
        }
        if (left.length) toast(left.map(r => r.file + " — " + (c.reasons[r.why] || c.left)).join(" · "));
      } finally { pane.inert = false; }
    }

    function notice() {
      const path = S.cur, record = copies.get(path);
      noticeBox.replaceChildren();
      noticeBox.hidden = !record;
      if (!record) return;
      noticeBox.append(el("span", {}, w.made.replace("{file}", () => name(record.source))),
        button(w.original, () => openFile(record.source)));
      if (record.undo) noticeBox.append(button(c.undo, () => undo(path, record)));
      const close = button("×", () => { copies.delete(path); notice(); }, "dismiss");
      close.setAttribute("aria-label", w.close);
      noticeBox.append(close);
    }

    async function make(file, id, panel, status) {
      if (S.building) return toast(c.busy);
      if (S.mdz?.refuse()) return;
      const format = S.exports.find(f => f.id === id);
      panel.inert = true;
      busy(true);
      status.textContent = w.working;
      let result;
      try {
        const left = await unsaved();
        if (left) throw Error(left);
        const answer = await api.build({ file, format: id, keep: false }, logLine);
        result = answer.result;
        if (!answer.ok || !result) throw Error(answer.summary || answer.message || c.failed);
        const saved = await AppConvert.make(file, format, async ({ output }) => {
          if (S.files[output]) return { code: "exists" };
          try { return await api.saveResult(result.id, output); }
          catch (e) { if (e.code === "exists") return { code: e.code }; throw e; }
        });
        copies.set(saved.file, { source: file, undo: saved.undo });
        S.mdz?.touched();
        await refresh();
        status.textContent = w.saved.replace("{file}", () => name(saved.file));
        if (S.cur === file) await openFile(saved.file);
        else toast(status.textContent);
      } catch (e) { status.textContent = e.message; }
      finally {
        if (result) api.discardResult(result.id).catch(() => {});
        panel.inert = false;
        busy(false);
      }
    }

    let current, timer;
    function leave() {
      clearTimeout(timer);
      const session = current;
      current = null;
      if (session?.id) api.wordCancel(session.id).catch(() => {});
      session?.task?.destroy().catch(() => {});
    }

    function preview(path, main, view) {
      const box = el("section", { className: "wordPreview", hidden: true });
      const status = el("span", { role: "status" });
      const showPage = button(w.showPage, start);
      const stop = button(w.stopPage, () => {
        leave();
        box.hidden = true;
        showPage.hidden = false;
        stop.hidden = true;
        status.textContent = "";
      });
      stop.hidden = true;
      main.append(showPage, stop, status);
      view.append(box);
      if (!S.mdz && S.settings.wordAutoPage === "1") timer = setTimeout(() => start(true), 600);
      async function start(automatic = false) {
        clearTimeout(timer);
        const session = current = {};
        showPage.hidden = true;
        stop.hidden = false;
        status.textContent = w.working;
        try {
          const { id } = await api.wordStart(path, automatic, +S.settings.wordCacheMiB);
          if (current !== session) return api.wordCancel(id);
          session.id = id;
          const result = await api.wordRender(id);
          session.id = null;
          if (current !== session) return;
          const pdf = await AppPdf.load();
          if (current !== session) return;
          const data = Uint8Array.from(atob(result.pdf), c => c.charCodeAt(0));
          session.task = pdf.getDocument({ data, isEvalSupported: false });
          const doc = await session.task.promise;
          if (current !== session) return;
          const count = el("span", { role: "status" }), sheet = el("div");
          const prev = button(w.prevPage, () => paint(index - 1)), next = button(w.nextPage, () => paint(index + 1));
          let index = 1;
          async function paint(n) {
            prev.disabled = next.disabled = true;
            const page = await doc.getPage(n);
            const bounds = page.getViewport({ scale: 1 });
            const viewport = page.getViewport({ scale: Math.min(1400 / bounds.width, 2400 / bounds.height) });
            const canvas = el("canvas", { width: viewport.width, height: viewport.height });
            await page.render({ canvasContext: canvas.getContext("2d"), viewport }).promise;
            sheet.replaceChildren(canvas);
            index = n;
            count.textContent = index + " / " + doc.numPages;
            prev.disabled = index === 1;
            next.disabled = index === doc.numPages;
            page.cleanup();
          }
          await paint(1);
          if (current !== session) return;
          box.replaceChildren(el("nav", { hidden: doc.numPages < 2 }, prev, count, next), sheet);
          status.textContent = result.omitted ? w.linkedLeft : "";
          stop.hidden = true;
          box.hidden = false;
        } catch (e) {
          if (current !== session) return;
          leave();
          showPage.hidden = false;
          stop.hidden = true;
          status.textContent = e.message;
        }
      }
    }

    function show(view, path) {
      const panel = el("div", { className: "wordPanel" }), status = el("div", { role: "status" });
      const picture = id => el("img", { alt: "", src: "convert/" + id + ".svg" });
      const actions = el("div", { className: "wordFormats" });
      const main = el("div", { className: "wordMain" }, picture("docx"), el("strong", {}, name(path)), el("span", { className: "dim" }, w.word));
      if (api.saveResult && !S.mdz?.readOnly()) {
        main.append(button(w.edit, () => make(path, "markdown", panel, status), "btn primary"),
          el("span", { className: "dim" }, w.explain, el("br"), w.stays), status);
        for (const id of ["pdf", "txt", "html"]) {
          if (id === "pdf" && !S.exports.find(f => f.id === id)?.office?.some(p => p.found)) {
            main.append(el("small", { className: "dim" }, w.needsOffice));
            continue;
          }
          const b = button(id === "pdf" ? "PDF" : w[id], () => make(path, id, panel, status), "wordFormat");
          b.setAttribute("aria-label", w[id]);
          b.prepend(picture(id));
          actions.append(b);
        }
        const more = button(c.more, () => convert(path), "wordFormat");
        more.setAttribute("aria-label", w.more);
        more.prepend(el("span", { className: "wordGrid", ariaHidden: "true" }, Array.from({ length: 9 }, () => el("i"))));
        actions.append(more);
      }
      if (own && !S.mdz?.readOnly()) main.append(button(w.own, () => own(path)));
      panel.append(main);
      if (actions.childElementCount) panel.append(el("div", { className: "wordSave" }, w.save, actions));
      view.append(panel);
      if (api.wordStart && !S.mdz?.readOnly() && S.exports.find(f => f.id === "pdf")?.office?.some(p => p.found)) {
        preview(path, main, view);
      }
    }
    return { show, notice, leave };
  }
  return { create };
})();
