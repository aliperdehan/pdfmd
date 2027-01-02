// THE EDITOR CONTRACT. The page talks to an editor only through these members, so the editor behind them can change (the vendored
// CodeMirror 6 here, a plain textarea as the fallback, the native TextKit 2 editor in a Mac panel later) without touching the UI:
//   setText(text, documentKey?)  forgetDocument(documentKey)  getText()  size()  onChange(fn())  onSelection(fn({from,to,line,start,at}))  selection()  setSelection(from,to,quiet)
//   (start: where the caret's line starts; at: the caret)  slice(from,to)  selectedSize()  selectedTexts()  (of every selection, a text of its own)
//   setReadOnly(on)  (the text can be selected and searched but not changed, by no key and no member below that puts something in; setText still shows another one)
//   setSyntax(table, name)  (colours: the table is syntax/syntaxes.json, name one of its syntaxes; a plain textarea cannot colour)
//   outside {take(key, edits, marks, text), marks(key), count(key), onChange(fn), next(kind?), keepAll(), keepMine(key), putAllBack()}  (what another program changed, by merge.js; null = cannot show it)
//   sizeChanged()  (the size of its letters, --ed-size, is another one)
//   setIndent(width, spaces, wrapped)  (how wide a tab is, whether Tab puts in spaces, and how far in the rows of a wrapped line go at most, in per cent of the width;
//   in a plain textarea Tab goes on to the next control and rows start at the left edge)
//   setPairs({brackets, words, limit})  (what is marked at the caret, by pairs.js; not in a plain textarea)
//   showFound(places)  (the matches of the find bar: start and end of each; [] = none; not in a plain textarea)  change([{from,to,insert}])  (in the order of
//   the text, one step for Undo; the focus stays where it is. quiet above: a textarea neither takes the focus)
//   topPlace()  showPlace(place)  onScroll(fn)  (the place at the top of the text, a line with a fraction, Infinity at the end, null when all of it is on the screen; js/together.js)
//   scrollTo(line, column?)  decorate(ranges[{from,to}], cls)  replaceSelection(text, selectInserted)  replaceRange(from, to, text, selFrom, selTo)  undo()  redo()  lineCount()  composing?()  focus()
(function () {
  "use strict";
  function plain(parent, initial) {
    const ta = document.createElement("textarea");
    ta.className = "plain"; ta.spellcheck = false; ta.value = initial || ""; parent.appendChild(ta);
    let changeFn = () => {}, selFn = () => {}, composing = false;
    const sel = () => { const a = ta.value.slice(0, ta.selectionStart).split("\n"); return { from: ta.selectionStart, to: ta.selectionEnd, line: a.length, start: ta.selectionStart - a[a.length - 1].length, at: ta.selectionStart }; };
    ta.addEventListener("input", () => { changeFn(ta.value); selFn(sel()); });
    ta.addEventListener("compositionstart", () => { composing = true; }); ta.addEventListener("compositionend", () => { composing = false; });
    for (const ev of ["keyup", "click", "select"]) ta.addEventListener(ev, () => selFn(sel()));
    return {
      kind: "textarea",
      setText(t) { ta.value = t; },
      forgetDocument() { /* a textarea has no saved CodeMirror state */ },
      getText: () => ta.value, size: () => ta.value.length,
      onChange(fn) { changeFn = fn; }, onSelection(fn) { selFn = fn; },
      selection: sel,
      setSelection(a, b, quiet) {
        if (!quiet) ta.focus();
        ta.setSelectionRange(a, b == null ? a : b); selFn(sel());
        if (quiet) ta.scrollTop = Math.max(0, ta.scrollHeight * (sel().line - 1) / ta.value.split("\n").length - ta.clientHeight / 3);      // a box without the focus does not follow its selection
      },
      showFound() { /* a textarea cannot mark a part of its text: the selected match is all that shows */ },
      change(changes) {
        if (ta.readOnly) return;
        let out = "", at = 0; for (const c of changes) { out += ta.value.slice(at, c.from) + c.insert; at = c.to; }
        const from = changes[0].from, to = at, back = document.activeElement; ta.focus(); ta.setSelectionRange(from, to);
        if (!document.execCommand("insertText", false, out.slice(from))) { ta.setRangeText(out.slice(from), from, to, "end"); ta.dispatchEvent(new Event("input")); }      // the command keeps Undo, where the browser has it
        if (back && back !== ta) back.focus();
      },
      scrollTo(line, column = 1) { const all = ta.value.split("\n"), at = all.slice(0, line - 1).join("\n").length + (line > 1 ? 1 : 0) + AppPlaces.offset(column, all[line - 1] || ""); ta.setSelectionRange(at, at); ta.blur(); ta.focus(); ta.scrollTop = (line - 3) * parseFloat(getComputedStyle(ta).lineHeight); },
      topPlace: () => (ta.scrollHeight <= ta.clientHeight + 1 ? null : ta.scrollTop <= 0 ? 1 : ta.scrollTop + ta.clientHeight >= ta.scrollHeight - 1 ? Infinity : 1 + ta.scrollTop / ta.scrollHeight * ta.value.split("\n").length),      // rows that are wrapped count alike: near enough for a plain box
      showPlace(place) { ta.scrollTop = place === Infinity ? ta.scrollHeight : (place - 1) / ta.value.split("\n").length * ta.scrollHeight; },
      onScroll(fn) { ta.addEventListener("scroll", fn, { passive: true }); },
      setSyntax() { /* a textarea cannot colour */ },
      setIndent(width) { ta.style.tabSize = width; },
      setReadOnly(on) { ta.readOnly = on; },
      setPairs() { /* a textarea cannot mark a part of its text */ },
      sizeChanged() {},
      slice: (from, to) => ta.value.slice(from, to),
      selectedSize: () => ta.selectionEnd - ta.selectionStart,
      selectedTexts: () => [ta.value.slice(ta.selectionStart, ta.selectionEnd)],
      outside: null,
      decorate() { /* a textarea cannot mark a range: the preview side still highlights */ },
      replaceSelection(text, selectInserted) { if (ta.readOnly) return; ta.focus(); ta.setRangeText(text, ta.selectionStart, ta.selectionEnd, selectInserted ? "select" : "end"); ta.dispatchEvent(new Event("input")); },
      replaceRange(from, to, text, selFrom, selTo) { if (ta.readOnly) return; ta.focus(); ta.setRangeText(text, from, to, "preserve"); ta.setSelectionRange(selFrom == null ? from + text.length : selFrom, selTo == null ? (selFrom == null ? from + text.length : selFrom) : selTo); ta.dispatchEvent(new Event("input")); },
      undo() { ta.focus(); document.execCommand("undo"); }, redo() { ta.focus(); document.execCommand("redo"); },
      lineCount: () => ta.value.split("\n").length,
      composing: () => composing,
      focus: () => ta.focus(),
    };
  }
  window.createEditor = function (kind, parent, initial, inline) {
    parent.textContent = "";
    if (kind === "codemirror" && window.AppEditorCM) return window.AppEditorCM(parent, initial, inline);
    return plain(parent, initial);
  };
})();
