export type Theme = "light" | "dark";
export type ThemePreference = Theme | "system";

export const THEME_PREFERENCE_KEY = "coresome-theme-preference";
export const THEME_KEY = "coresome-theme";
export const THEME_EVENT = "coresome-theme-change";

function isPreference(value: string | null): value is ThemePreference {
  return value === "light" || value === "dark" || value === "system";
}

export function preferredThemePreference(): ThemePreference {
  const stored = localStorage.getItem(THEME_PREFERENCE_KEY);
  if (isPreference(stored)) return stored;
  const legacy = localStorage.getItem(THEME_KEY);
  if (legacy === "light" || legacy === "dark") return legacy;
  return "system";
}

export function resolveTheme(preference: ThemePreference): Theme {
  if (preference === "light" || preference === "dark") return preference;
  return window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
}

export function preferredTheme(): Theme {
  return resolveTheme(preferredThemePreference());
}

export function applyTheme(theme: Theme | ThemePreference, preference?: ThemePreference) {
  const resolved = theme === "system" ? resolveTheme("system") : theme;
  const root = document.documentElement;
  root.dataset.theme = resolved;
  root.style.colorScheme = resolved;
  const color = getComputedStyle(root).getPropertyValue("--bg").trim();
  if (color) document.querySelector('meta[name="theme-color"]')?.setAttribute("content", color);
  try {
    localStorage.setItem(THEME_KEY, resolved);
    if (preference) localStorage.setItem(THEME_PREFERENCE_KEY, preference);
  } catch {
    // Theme persistence is optional in hardened browser storage contexts.
  }
}

export function setThemePreference(preference: ThemePreference, notify = true) {
  const resolved = resolveTheme(preference);
  applyTheme(resolved, preference);
  if (notify) {
    window.dispatchEvent(new CustomEvent(THEME_EVENT, { detail: { preference, resolved } }));
  }
  return resolved;
}

let initialized = false;
export function initializeThemeSync() {
  if (initialized) return;
  initialized = true;
  window.addEventListener("storage", (event) => {
    if (event.key !== THEME_PREFERENCE_KEY && event.key !== THEME_KEY) return;
    applyTheme(preferredTheme());
    window.dispatchEvent(new CustomEvent(THEME_EVENT, { detail: { preference: preferredThemePreference() } }));
  });
  window.matchMedia("(prefers-color-scheme: dark)").addEventListener("change", () => {
    if (preferredThemePreference() === "system") {
      setThemePreference("system", false);
      window.dispatchEvent(new CustomEvent(THEME_EVENT, { detail: { preference: "system" } }));
    }
  });
}
