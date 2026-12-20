(function () {
  try {
    var pref = localStorage.getItem("coresome-theme-preference");
    if (pref !== "light" && pref !== "dark") pref = "dark";
    var theme = pref;
    document.documentElement.dataset.theme = theme;
    document.documentElement.style.colorScheme = theme;
    document.querySelector('meta[name="theme-color"]').content = theme === "light" ? "#f7f9fc" : "#05070e";
    var favicon = document.querySelector("#theme-favicon");
    if (favicon && favicon.dataset[theme]) favicon.href = favicon.dataset[theme];
    localStorage.setItem("coresome-theme-preference", theme);
    localStorage.setItem("coresome-theme", theme);
  } catch (_) {}
})();
