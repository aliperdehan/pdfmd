// LOOK. Whether the window is drawn light or dark: `data-look` on the page's root, which css/app.css goes by. The colours of the text decide it for both appearances of
// the system ({light: {dark}, dark: {dark}}, from js/colours.js or from the Mac app); until they are known, the answer of last time, else the system's. Loaded in the
// head, so that a window that ends up dark does not start white.
(function () {
  "use strict";
  const system = matchMedia("(prefers-color-scheme: dark)"), app = window.__colophonColours;
  let looks = app;
  if (!looks) try { looks = JSON.parse(localStorage.getItem("app.look")); } catch { /* private mode */ }
  function draw() {
    const mine = (looks || {})[system.matches ? "dark" : "light"];
    document.documentElement.dataset.look = (mine && typeof mine.dark === "boolean" ? mine.dark : system.matches) ? "dark" : "light";
  }
  function use(both) {
    looks = { light: { dark: both.light.dark }, dark: { dark: both.dark.dark } };
    if (!app) try { localStorage.setItem("app.look", JSON.stringify(looks)); } catch { /* private mode */ }
    draw();
  }
  system.addEventListener("change", draw); draw();
  window.AppLook = { use };
})();
