// KEYS. How a shortcut of commands.json is written, shown and recognised, on every system. "⇧⌘S" (the Mac's way) and "Ctrl+Shift+S" are both read;
// Return, Tab, Space, Up and Down are written as words. Pure functions, no page: app.js asks them, tests/test_command_table.py runs them under node.
(function (root) {
  "use strict";
  const ORDER = ["ctrl", "alt", "shift", "meta"], SIGNS = { "⌃": "ctrl", "⌥": "alt", "⇧": "shift", "⌘": "meta" }, WORDS = { ctrl: "Ctrl", alt: "Alt", shift: "Shift", meta: "Win" };
  const NAMED = { Enter: "Return", ArrowUp: "Up", ArrowDown: "Down", Tab: "Tab", " ": "Space" };
  const PLACES = { Comma: ",", Period: ".", Slash: "/", Equal: "=", Minus: "-", Semicolon: ";", Quote: "'", BracketLeft: "[", BracketRight: "]", Backslash: "\\", Backquote: "`" };
  const chord = (mods, key) => (key ? ORDER.filter(m => mods.has(m)).concat(key).join("+") : "");

  // a written key as one word, the same for every way of writing it ("" when it is none): "ctrl+shift+S"
  function parse(text) {
    const mods = new Set(); let rest = text || "";
    while (SIGNS[rest[0]]) { mods.add(SIGNS[rest[0]]); rest = rest.slice(1); }
    for (let m; (m = /^(ctrl|alt|shift|win)\+(?=.)/i.exec(rest)); rest = rest.slice(m[0].length)) mods.add(m[1].toLowerCase() === "win" ? "meta" : m[1].toLowerCase());
    return chord(mods, rest.length === 1 ? rest.toUpperCase() : /^(Return|Tab|Space|Up|Down)$/.test(rest) ? rest : "");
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
    const named = NAMED[e.key], typed = !e.altKey && /^[!-~]$/.test(e.key || "") ? e.key : "";
    if (named) return chord(mods, named);
    if (/[a-z]/i.test(typed)) return chord(mods, typed.toUpperCase());
    if (place) return chord(mods, place[1] || place[2]);
    return chord(mods, (foreign || !typed || e.shiftKey ? sign : typed) || typed);
  }
  root.AppKeys = { parse, keyOf, label, pressed };
})(typeof window === "undefined" ? globalThis : window);
