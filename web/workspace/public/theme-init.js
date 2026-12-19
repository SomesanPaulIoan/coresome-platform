(function () {
  try {
    var pref = localStorage.getItem("coresome-theme-preference");
    if (pref !== "light" && pref !== "dark" && pref !== "system") pref = "system";
    var theme = pref === "system" ? (matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light") : pref;
    document.documentElement.dataset.theme = theme;
    document.documentElement.style.colorScheme = theme;
  } catch (_) {}
})();
