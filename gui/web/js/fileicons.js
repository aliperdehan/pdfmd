// THE ICONS OF THE FILE LIST. Which icon a file has, by the table that the Mac app reads too (fileicons.json): a mark for its type, by its last ending.
// `look` is the setting `fileIcons`: "colour" (the mark in the colour of its group), "plain" (in the list's grey), "page" (small, on a sheet), "simple" (none of
// these: css/icons.css's own few). Pure functions, no page.
(function (root) {
  "use strict";
  const HEX = /^#[0-9a-f]{6}$/i;
  const typeOf = (table, name) => { const end = /\.([^./]+)$/.exec(name || ""); return (end && Object.values(table.types).find(t => t.endings.includes(end[1].toLowerCase()))) || null; };
  // {mask, colour}: the drawing as a CSS image and the group's key, null for the list's grey; null = the icon that the list has anyway
  function icon(table, name, look) {
    const type = table && look !== "simple" ? typeOf(table, name) : null;
    return type && { mask: 'url("data:image/svg+xml,' + encodeURIComponent(table.svg.replace("%s", type[look === "page" ? "page" : "sign"])) + '")', colour: look === "colour" ? type.colour : null };
  }
  // a group's colours, [light, dark]: its own (color.KEY, "#RRGGBB" or "#LIGHT,#DARK"), else the table's
  function colours(table, key, setting) {
    const own = (setting("color." + key) || "").split(",").map(c => c.trim()), usual = table.colours[key];
    return HEX.test(own[0]) ? [own[0], HEX.test(own[1] || "") ? own[1] : own[0]] : [usual.light, usual.dark];
  }
  // by the look of the window, which a dark theme makes dark whatever the system has; `mine` = {KEY: [light, dark]} from the Mac's Settings window
  function css(table, setting, mine) {
    const rows = Object.keys(table.colours).map(key => [key, ...((mine && mine[key]) || colours(table, key, setting))]);
    return [":root", ':root[data-look="dark"]'].map((where, i) => `${where} { ${rows.map(r => `--${r[0]}: ${r[i + 1]};`).join(" ")} }`).join(" ");
  }
  root.AppFileIcons = { typeOf, icon, colours, css };
})(typeof window === "undefined" ? globalThis : window);
