// A whole original can be damaged or password-protected. Do not require PDF.js to open it.
function wholePdfMenu({ dialog, list, view, el, button, model, docs, ctx, words, run }) {
  const heading = el("small", "");
  const section = el("section", "", heading);
  dialog.append(section);
  const controls = [];
  for (const [tool, title] of Object.entries(words.actions)) {
    const b = button("", title, () => {
      dialog.close();
      choose(tool, title);
    });
    b.disabled = true;
    controls.push(b);
    list.push({ b, title });
    section.append(b);
  }
  ctx.api.trays({ tool: "available" }).catch(() => ({})).then(result => {
    heading.textContent = words.title;
    if (result.qpdf) controls.forEach(b => { b.disabled = false; });
    else section.append(el("small", "", words.missing), el("small", "", words.get));
  });

  function choose(tool, title) {
    const panel = el("dialog", "ptDetails ptWhole");
    panel.setAttribute("aria-label", title);
    panel.append(el("h3", "", title), el("p", "", words.scope), el("p", "", words[tool]));
    const sources = new Map();
    for (const page of model.pages().filter(model.chosen)) sources.set(page.file, docs.get(page.file).name);
    for (const [file, doc] of docs) sources.set(file, doc.name);
    if (!ctx.reader) {
      for (const entry of ctx.tree()) if (/\.pdf$/i.test(entry.name)) sources.set(entry.name, entry.name);
    }
    const select = el("select", ""), pick = el("input", "");
    const files = [...sources.keys()];
    for (const [i, name] of [...sources.values()].entries()) select.add(new Option(name, i));
    if (files.length) panel.append(el("label", "", words.title, select));
    pick.type = "file"; pick.accept = ".pdf";
    pick.onchange = () => { select.disabled = !!pick.files.length; };
    panel.append(el("label", "", words.file, pick));
    const fields = {};
    for (const field of tool === "add" ? ["password", "owner"] : tool === "remove" ? ["owner"] : []) {
      const input = el("input", "");
      input.type = "password";
      input.autocomplete = "off";
      input.required = true;
      fields[field] = input;
      panel.append(el("label", "", words[field], input));
    }
    const save = button("cvSave", words.save, () => {
      const request = { tool, source: pick.files[0] || files[select.selectedIndex] };
      if (tool === "add") request.owner = fields.owner.value;
      if (fields.owner) request.password = (fields.password || fields.owner).value;
      panel.close();
      run(request);
    });
    panel.oninput = () => {
      save.disabled = (!pick.files.length && !files.length) || Object.values(fields).some(input => !input.value);
    };
    panel.onclose = () => {
      for (const input of Object.values(fields)) input.value = "";
      panel.remove();
    };
    panel.append(button("cvAction", ctx.words.cancel, () => panel.close()), save);
    panel.oninput();
    view.append(panel);
    panel.showModal();
  }
}
