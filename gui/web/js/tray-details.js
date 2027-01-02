function trayNumberText(settings, index, length) {
  const first = settings.start - Number(settings.skip);
  const suffix = settings.total ? " / " + (first + length - 1) : "";
  return settings.prefix + (first + index) + suffix;
}

function drawTrayNumber(canvas, settings, text, bounds, geometry, rotation) {
  let width = bounds.width;
  if (geometry?.paper) width = geometry.paper === "A4" ? 210 * 72 / 25.4 : 612;
  else if (geometry?.crop) {
    const [x, y, r, b] = geometry.crop;
    width *= rotation % 180 ? b - y : r - x;
  }
  const scale = canvas.width / width, inset = settings.margin * scale;
  const ctx = canvas.getContext("2d");
  ctx.save();
  ctx.globalCompositeOperation = "source-over";
  ctx.font = settings.size * scale + "px sans-serif";
  ctx.textAlign = settings.horizontal === "centre" ? "center" : settings.horizontal;
  ctx.textBaseline = settings.vertical;
  ctx.fillStyle = "#000";
  const x = { left: inset, centre: canvas.width / 2, right: canvas.width - inset };
  ctx.fillText(text, x[settings.horizontal], settings.vertical === "top" ? inset : canvas.height - inset);
  ctx.restore();
}

function trayNumbers({ view, model, words, el, button, draw, cancel }) {
  const w = words.numbering, dialog = el("dialog", "ptDetails ptNumbers");
  const rows = model.affected(), current = rows.map(row => model.numbering(row)).find(Boolean);
  const settings = current || { horizontal: "centre", vertical: "bottom", start: 1, size: 12, margin: 24 };
  dialog.setAttribute("aria-label", w.title);
  dialog.onclose = () => dialog.remove();
  dialog.append(el("h3", "", w.title), el("p", "", w.scope));
  function field(label, tag = "input") {
    const control = el(tag, "");
    control.setAttribute("aria-label", label);
    dialog.append(el("label", "", label, control));
    return control;
  }
  function numeric(key, min, max) {
    const input = field(w[key]);
    input.type = "number"; input.required = true;
    input.min = min; input.max = max; input.value = settings[key];
    return input;
  }
  const position = field(w.position, "select"), format = field(w.format, "select");
  ["top-left", "top-centre", "top-right", "bottom-left", "bottom-centre", "bottom-right"]
    .forEach((key, i) => position.add(new Option(w.positions[i], key)));
  position.value = settings.vertical + "-" + settings.horizontal;
  format.add(new Option("1", "plain"));
  format.add(new Option("1 / N", "total"));
  format.value = settings.total ? "total" : "plain";
  const prefix = field(words.prefix);
  prefix.maxLength = 80; prefix.value = settings.prefix || "";
  const start = numeric("start", 1, 999999), size = numeric("size", 6, 72), margin = numeric("margin", 0, 720);
  const skip = field(w.skip);
  skip.type = "checkbox"; skip.checked = !!settings.skip;
  const sample = el("output", "");
  function values() {
    const [vertical, horizontal] = position.value.split("-");
    return { vertical, horizontal, prefix: prefix.value, total: format.value === "total",
      start: start.valueAsNumber, size: size.valueAsNumber, margin: margin.valueAsNumber, skip: skip.checked };
  }
  function finish(value) {
    model.number(value);
    dialog.close();
    draw();
  }
  const apply = button("cvSave", words.apply, () => finish(values()));
  dialog.oninput = () => {
    apply.disabled = [start, size, margin].some(input => !input.validity.valid);
    const row = rows.find(r => r.length > Number(skip.checked));
    sample.textContent = !row || apply.disabled ? "" : trayNumberText(values(), Number(skip.checked), row.length);
  };
  dialog.append(sample);
  if (current) dialog.append(button("cvAction", w.remove, () => finish(undefined)));
  dialog.append(button("cvAction", cancel, () => dialog.close()), apply);
  dialog.oninput();
  view.append(dialog);
  dialog.showModal();
}

// Show local file information as text. Never interpret metadata as markup.
function trayDetails(inspect, { view, model, docs, words, el, button, draw, cancel }) {
  const dialog = el("dialog", "ptDetails");
  const heading = inspect ? words.details : words.labels;
  dialog.setAttribute("aria-label", heading);
  dialog.onclose = () => dialog.remove();
  dialog.append(el("h3", "", heading));
  const rows = model.affected();
  const apply = button("cvSave", inspect ? words.removeDetails : words.apply, () => {
    if (inspect) model.hide();
    else model.labels(front.valueAsNumber, prefix.value);
    dialog.close();
    draw();
  });
  const front = el("input", ""), prefix = el("input", "");
  if (inspect) {
    const files = new Set(rows.flat().filter(p => !p.blank).map(p => p.file));
    for (const file of files) {
      const doc = docs.get(file), list = el("dl", "");
      dialog.append(el("strong", "", doc.name), list);
      doc.pdf.getMetadata().then(({ info }) => {
        for (const [key, label] of Object.entries(words.fields)) {
          if (info[key]) list.append(el("dt", "", label), el("dd", "", String(info[key])));
        }
        if (!list.children.length) list.textContent = words.missing;
      }).catch(() => { list.textContent = words.missing; });
    }
    dialog.append(el("p", "", words.scope));
  } else {
    front.type = "number"; front.min = 0; front.max = Math.min(...rows.map(row => row.length));
    front.value = 0; front.required = true;
    front.oninput = () => { apply.disabled = !front.validity.valid; };
    dialog.append(el("label", "", words.front, front), el("label", "", words.prefix, prefix));
  }
  dialog.append(button("cvAction", cancel, () => dialog.close()), apply);
  view.append(dialog);
  dialog.showModal();
}
