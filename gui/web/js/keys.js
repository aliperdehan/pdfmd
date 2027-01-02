// KEYS. How a shortcut of commands.json is written, shown and recognised, on every system. "⇧⌘S" (the Mac's way) and "Ctrl+Shift+S" are both read;
// Return, Tab, Space, Up, Down and F1 to F12 are written as words. Pure functions, no page: app.js asks them, tests/test_command_table.py runs them under node.
(function (root) {
  "use strict";
  const ORDER = ["ctrl", "alt", "shift", "meta"], SIGNS = { "⌃": "ctrl", "⌥": "alt", "⇧": "shift", "⌘": "meta" }, WORDS = { ctrl: "Ctrl", alt: "Alt", shift: "Shift", meta: "Win" };
  const NAMED = { Enter: "Return", ArrowUp: "Up", ArrowDown: "Down", Tab: "Tab", " ": "Space" };
  const SHOWN = { Enter: "Return", "↩": "Return", "⇥": "Tab", "↑": "Up", "↓": "Down" };          // what `label` writes is read too
  const PLACES = { Comma: ",", Period: ".", Slash: "/", Equal: "=", Minus: "-", Semicolon: ";", Quote: "'", BracketLeft: "[", BracketRight: "]", Backslash: "\\", Backquote: "`" };
  const chord = (mods, key) => (key ? ORDER.filter(m => mods.has(m)).concat(key).join("+") : "");

  // The Windows shell also accepts modified function keys through F24.
  const extended = key => root.__colophonHost?.editableFolder && /^F(1[3-9]|2[0-4])$/.test(key);

  // a written key as one word, the same for every way of writing it ("" when it is none): "ctrl+shift+S"
  function parse(text) {
    const mods = new Set(); let rest = text || "";
    while (SIGNS[rest[0]]) { mods.add(SIGNS[rest[0]]); rest = rest.slice(1); }
    for (let m; (m = /^(ctrl|alt|shift|win)\+(?=.)/i.exec(rest)); rest = rest.slice(m[0].length)) mods.add(m[1].toLowerCase() === "win" ? "meta" : m[1].toLowerCase());
    rest = SHOWN[rest] || rest;
    return chord(mods, rest.length === 1 ? rest.toUpperCase() : /^(Return|Tab|Space|Up|Down|F[1-9]|F1[0-2])$/.test(rest) || extended(rest) ? rest : "");
  }
  // the key a command has on this system: what is written for Windows and Linux, else the Mac's with Ctrl, Alt and Shift ("" = none; a key with ⌃ has no other form)
  function keyOf(command, mac) {
    if (mac || command.win !== undefined) return parse(mac ? command.mac : command.win);
    const parts = parse(command.mac).split("+");
    return parts.includes("ctrl") ? "" : chord(new Set(parts.slice(0, -1).map(p => (p === "meta" ? "ctrl" : p))), parts.at(-1));
  }
  // for people: "⇧⌘↩" on the Mac, "Ctrl+Shift+Enter" elsewhere
  function label(key, mac) {
    if (!key) return "";
    const parts = key.split("+"), last = parts.pop(), shown = (mac ? { Return: "↩", Tab: "⇥", Up: "↑", Down: "↓" } : { Return: "Enter" })[last] || last;
    return mac ? Object.keys(SIGNS).filter(s => parts.includes(SIGNS[s])).join("") + shown : parts.map(p => WORDS[p]).concat(shown).join("+");
  }
  // The key of an event. A Latin letter counts as it is written on the keyboard (Z on a German one too); where the layout is another script, or ⌥ makes
  // another character of the letter, the place on the keyboard counts. AltGr types characters and is no shortcut.
  let foreign = false;                    // the last letter was not a Latin one: signs such as / count by their place too
  function pressed(e) {
    if (e.getModifierState && e.getModifierState("AltGraph")) return "";
    const mods = new Set(ORDER.filter(m => e[m + "Key"])), place = /^(?:Key([A-Z])|Digit([0-9]))$/.exec(e.code || ""), sign = PLACES[e.code];
    if (!e.altKey && [...e.key || ""].length === 1 && /\p{L}/u.test(e.key)) foreign = !/[a-z]/i.test(e.key);
    const named = NAMED[e.key] || (/^F([1-9]|1[0-2])$/.test(e.key || "") || extended(e.key) ? e.key : ""), typed = !e.altKey && /^[!-~]$/.test(e.key || "") ? e.key : "";
    if (named) return chord(mods, named);
    if (/[a-z]/i.test(typed)) return chord(mods, typed.toUpperCase());
    if (place) return chord(mods, place[1] || place[2]);
    return chord(mods, (foreign || !typed || e.shiftKey ? sign : typed) || typed);
  }
  // The letter or sign of an event in small letters, for a window with fixed keys (the PDF reader): what is typed, or the place on the keyboard where that is no Latin character ("s" for Ctrl+ы).
  const letter = e => (/^[!-~]$/.test(e.key || "") ? e.key : pressed(e).split("+").pop() || e.key || "").toLowerCase();
  // The keys in force (command -> key) when a person has chosen some: `own` holds those as they are written, "none" takes a key away. An own key is refused,
  // and the table's stays, when it is no key, when it is one of `taken` (no command's, but in use), or when another command of the same kind of window has it;
  // of two own keys that meet, the later one. `refused` says why: "" (no key), the taken key, or the other command.
  // The Mac app has the same rule in Shortcuts.swift; tests/fixtures/shortcut-cases.json holds what both must answer.
  function inForce(commands, ids, own, mac, taken = []) {
    const table = Object.fromEntries(ids.map(id => [id, keyOf(commands[id], mac)])), keys = { ...table }, refused = {};
    const meet = (a, b) => !commands[a].in || !commands[b].in || commands[a].in.some(kind => commands[b].in.includes(kind));
    for (const id of ids.filter(i => typeof own[i] === "string")) {
      const text = own[id].trim(), key = parse(text), held = taken.find(k => parse(k) === key);
      if (/^none$/i.test(text)) keys[id] = "";
      else if (!/(^|\+)(ctrl|alt|meta)\+|(^|\+)F\d+$/.test(key)) refused[id] = "";
      else if (held) refused[id] = held;
      else keys[id] = key;
    }
    const mine = id => keys[id] && keys[id] !== table[id];
    const clash = () => { for (const [i, id] of ids.entries()) { const other = mine(id) && ids.find((o, j) => o !== id && keys[o] === keys[id] && meet(o, id) && !(mine(o) && j > i)); if (other) return [id, other]; } };
    for (let hit; (hit = clash()); keys[hit[0]] = table[hit[0]]) refused[hit[0]] = hit[1];         // back to the table's key, which may meet another own one
    return { keys, refused };
  }
  root.AppKeys = { parse, keyOf, label, pressed, letter, inForce };
})(typeof window === "undefined" ? globalThis : window);
