// Applies the terminal's stored theme to the static SahiScript pages before
// first paint, mirroring the contract in web/js/splash-theme.js.
(function () {
  var stored = null;
  try {
    stored = window.localStorage.getItem("themeMode");
  } catch (e) {
    // Storage access can throw in sandboxed contexts; fall back to the OS.
  }
  var dark = window.matchMedia("(prefers-color-scheme: dark)");
  var apply = function () {
    document.documentElement.dataset.theme =
      stored === "light" || stored === "dark"
        ? stored
        : dark.matches
          ? "dark"
          : "light";
  };
  apply();
  // The OS setting can change after load, and the media query can settle late,
  // so follow it rather than reading it once.
  if (dark.addEventListener) dark.addEventListener("change", apply);
})();
