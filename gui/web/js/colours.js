// COLOURS. What the editor's text is drawn in: the roles of the syntax table (a heading, a link, math ...) by a colour theme, as the Mac app does it
// (gui/mac/Sources/Settings/Palette.swift). A theme (themes/*.cottheme, CotEditor's format) colours ten categories and the canvas; a role takes the first of
//   1. its own colour, the setting color.ROLE ("#RRGGBB", or "#LIGHT,#DARK"),
//   2. the theme's colour for its category (category.ROLE puts it in another one; "text" = not coloured),
//   3. the pair in the syntax table, when there is no such theme.
// With themeCanvas off the theme colours the roles only. `dark` = the window around the text: dark when the canvas is darker than its text, so that a dark theme never sits in
// a white window; with themeWindow off, and without a canvas, as the system has it. Pure functions, no page.
(function (root) {
  "use strict";
  const HEX = /^#?([0-9a-f]{6})([0-9a-f]{2})?$/i;
  const rgb = hex => { const m = HEX.exec((hex || "").trim()); return m ? [0, 2, 4].map(i => parseInt(m[1].slice(i, i + 2), 16)) : null; };
  const hex = c => "#" + c.map(v => Math.round(v).toString(16).padStart(2, "0")).join("");
  const mix = (a, b, part) => { const x = rgb(a), y = rgb(b); return hex(x.map((v, i) => v * part + y[i] * (1 - part))); };

  const light = c => { const [r, g, b] = rgb(c); return .2126 * r + .7152 * g + .0722 * b; };

  // {roles: {ROLE: "#rrggbb"}, text, background, caret, selection, dark} for the light or the dark appearance; null = the page's own colour
  function resolve(table, themes, setting, dark) {
    const theme = themes[setting(dark ? "themeDark" : "theme")] || themes[setting("theme")] || null, canvas = !!theme && setting("themeCanvas") !== "0", roles = {};
    for (const r of table.roles) {
      const own = (setting("color." + r.key) || "").split(","), mine = rgb(own[0]) && (dark ? rgb(own[1]) || rgb(own[0]) : rgb(own[0]));
      const category = setting("category." + r.key) || r.category;
      if (mine) roles[r.key] = hex(mine);
      else if (category === "text") roles[r.key] = canvas ? theme.text : null;
      else roles[r.key] = theme ? theme[category] || theme.text : r[dark ? "dark" : "light"];
    }
    const of = key => (canvas && theme[key]) || null;
    const text = of("text"), background = of("background"), follows = setting("themeWindow") !== "0" && text && background;
    const own = (setting("color.lineNumbers") || "").split(","), numbers = rgb(own[0]) && hex((dark && rgb(own[1])) || rgb(own[0]));
    return { roles, text, background, numbers: numbers || null, caret: of("insertionPoint"), selection: of("selection"), dark: follows ? light(background) < light(text) : !!dark };
  }

  // the style sheet for both appearances; `look` = {light, dark} as `resolve` makes them, or as the Mac's window hands them over
  function css(table, look) {
    const vars = c => table.roles.map(r => `--syn-${r.key}: ${c.roles[r.key] || "var(--ed-fg)"};`).join(" ")
      + (c.text ? ` --ed-fg: ${c.text};` : "") + (c.background ? ` --ed-bg: ${c.background};` : "") + (c.selection ? ` --ed-sel: ${c.selection};` : "") + (c.caret ? ` --ed-caret: ${c.caret};` : "") + (c.numbers ? ` --ed-numbers: ${c.numbers};` : "")
      + (c.text && c.background ? ` --ed-dim: ${mix(c.text, c.background, .45)}; --ed-line: ${mix(c.text, c.background, .06)};` : "");      // line numbers and the caret's line stay readable on any canvas
    return `:root[data-look] { ${vars(look.light)} } @media (prefers-color-scheme: dark) { :root[data-look] { ${vars(look.dark)} } } #editor .cm-content, #editor textarea { caret-color: var(--ed-caret, var(--ed-fg)); } #editor .cm-cursor { border-left-color: var(--ed-caret, var(--ed-fg)); } `
      + table.roles.map(r => `.syn-${r.key} { color: var(--syn-${r.key}); ${(r.style || "").includes("bold") ? "font-weight: 700; " : ""}${(r.style || "").includes("italic") ? "font-style: italic; " : ""}}`).join(" ");
  }
  root.AppColours = { resolve, css };
})(typeof window === "undefined" ? globalThis : window);
