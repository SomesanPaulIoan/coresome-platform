export type Theme = "light" | "dark";
export type ThemePreference = Theme;

export const THEME_PREFERENCE_KEY = "coresome-theme-preference";
export const THEME_KEY = "coresome-theme";
export const THEME_EVENT = "coresome-theme-change";

function isPreference(value: string | null): value is ThemePreference {
  return value === "light" || value === "dark";
}

export function currentTheme(): Theme {
  return document.documentElement.dataset.theme === "light" ? "light" : "dark";
}

export function preferredTheme(): Theme {
  try {
    const stored = localStorage.getItem(THEME_PREFERENCE_KEY);
    if (isPreference(stored)) return stored;
    const legacy = localStorage.getItem(THEME_KEY);
    if (isPreference(legacy)) return legacy;
  } catch {
    // The current document still has a theme when browser storage is blocked.
  }
  return currentTheme();
}

// Rendering a change from another tab must never write an older value back.
export function applyTheme(theme: Theme) {
  const root = document.documentElement;
  root.dataset.theme = theme;
  root.style.colorScheme = theme;
  const color = getComputedStyle(root).getPropertyValue("--bg").trim();
  if (color) document.querySelector('meta[name="theme-color"]')?.setAttribute("content", color);
  const favicon = document.querySelector<HTMLLinkElement>("#theme-favicon");
  if (favicon?.dataset[theme]) favicon.href = favicon.dataset[theme]!;
}

export function setThemePreference(preference: ThemePreference, notify = true) {
  const resolved = preference === "light" ? "light" : "dark";
  applyTheme(resolved);
  try {
    // Older tabs may read the preference as soon as the legacy key changes.
    localStorage.setItem(THEME_PREFERENCE_KEY, resolved);
    localStorage.setItem(THEME_KEY, resolved);
  } catch {
    // The active document still tracks the selection if writes are blocked.
  }
  if (notify) {
    window.dispatchEvent(new CustomEvent(THEME_EVENT, { detail: { preference: resolved, resolved, manual: true } }));
  }
  return resolved;
}

let initialized = false;
export function initializeThemeSync() {
  if (initialized) return;
  initialized = true;
  window.addEventListener("storage", (event) => {
    if (event.key !== THEME_PREFERENCE_KEY && event.key !== THEME_KEY) return;
    const preference = preferredTheme();
    if (preference === currentTheme()) return;
    applyTheme(preference);
    window.dispatchEvent(new CustomEvent(THEME_EVENT, { detail: { preference, manual: false } }));
  });
}
