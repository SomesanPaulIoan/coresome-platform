export type Theme = "light" | "dark";

export function preferredTheme(): Theme {
  return localStorage.getItem("coresome-theme") === "light" ? "light" : "dark";
}

// Both documents use the same palette, including the browser toolbar.
export function applyTheme(theme: Theme) {
  const root = document.documentElement;
  root.dataset.theme = theme;
  const color = getComputedStyle(root).getPropertyValue("--bg").trim();
  document.querySelector('meta[name="theme-color"]')?.setAttribute("content", color);
}
