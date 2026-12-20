export type Theme = "light" | "dark";
export type ThemePreference = Theme;

export const THEME_PREFERENCE_KEY = "coresome-theme-preference";
export const THEME_KEY = "coresome-theme";
export const THEME_EVENT = "coresome-theme-change";

function isPreference(value: string | null): value is ThemePreference {
  return value === "light" || value === "dark";
}

export function preferredThemePreference(): ThemePreference {
  const stored = localStorage.getItem(THEME_PREFERENCE_KEY);
  if (isPreference(stored)) return stored;
  const legacy = localStorage.getItem(THEME_KEY);
  const preference: ThemePreference = isPreference(legacy) ? legacy : "dark";
  try {
    localStorage.setItem(THEME_PREFERENCE_KEY, preference);
    localStorage.setItem(THEME_KEY, preference);
  } catch {
    // Theme persistence is optional in hardened browser storage contexts.
  }
  return preference;
}

export function resolveTheme(preference: ThemePreference): Theme {
  return preference === "light" ? "light" : "dark";
}

export function preferredTheme(): Theme {
  return resolveTheme(preferredThemePreference());
}

export function applyTheme(theme: Theme | ThemePreference, preference?: ThemePreference) {
  const resolved: Theme = theme === "light" ? "light" : "dark";
  const savedPreference: ThemePreference = (preference ?? resolved) === "light" ? "light" : "dark";
  const root = document.documentElement;
  root.dataset.theme = resolved;
  root.style.colorScheme = resolved;
  const color = getComputedStyle(root).getPropertyValue("--bg").trim();
  if (color) document.querySelector('meta[name="theme-color"]')?.setAttribute("content", color);
  const favicon = document.querySelector<HTMLLinkElement>("#theme-favicon");
  if (favicon?.dataset[resolved]) favicon.href = favicon.dataset[resolved]!;
  try {
    localStorage.setItem(THEME_KEY, resolved);
    localStorage.setItem(THEME_PREFERENCE_KEY, savedPreference);
  } catch {
    // Theme persistence is optional in hardened browser storage contexts.
  }
}

export function setThemePreference(preference: ThemePreference, notify = true) {
  const normalized: ThemePreference = preference === "light" ? "light" : "dark";
  const resolved = resolveTheme(normalized);
  applyTheme(resolved, normalized);
  if (notify) {
    window.dispatchEvent(new CustomEvent(THEME_EVENT, { detail: { preference: normalized, resolved } }));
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
}
