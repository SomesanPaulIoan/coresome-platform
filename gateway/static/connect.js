(() => {
  "use strict";
  const status = document.getElementById("status");
  const rawHash = window.location.hash.replace(/^#/, "");
  const hashParams = new URLSearchParams(rawHash);
  const code = hashParams.get("code") || rawHash;
  const requestedTheme = hashParams.get("theme");
  const themePreference = ["light", "dark", "system"].includes(requestedTheme)
    ? requestedTheme
    : "system";
  const resolvedTheme = themePreference === "system"
    ? (window.matchMedia("(prefers-color-scheme: light)").matches ? "light" : "dark")
    : themePreference;
  try {
    localStorage.setItem("coresome-theme-preference", themePreference);
    localStorage.setItem("coresome-theme", resolvedTheme);
  } catch (_) {
    // Storage can be unavailable in hardened browser contexts; the server
    // still issues a one-time code and the destination defaults safely.
  }
  window.history.replaceState(null, "", window.location.pathname);
  if (!/^[A-Za-z0-9_-]{20,256}$/.test(code)) {
    status.textContent = "This workspace link is invalid or has expired. Return to Coresome and open the tool again.";
    return;
  }
  async function consume() {
    status.textContent = "Checking your one-time access link…";
    let networkError = null;
    for (let attempt = 0; attempt < 3; attempt += 1) {
      try {
        const response = await fetch("/session/consume", {
          method: "POST",
          credentials: "same-origin",
          cache: "no-store",
          headers: {
            "Content-Type": "application/json",
            "Accept": "application/json"
          },
          body: JSON.stringify({ code })
        });
        const payload = await response.json().catch(() => ({}));
        if (!response.ok) {
          throw new Error(payload.message || "Workspace access was denied.");
        }
        if (typeof payload.next !== "string" || !payload.next.startsWith("/")) {
          throw new Error("The workspace gateway returned an invalid destination.");
        }
        try {
          localStorage.setItem("coresome-theme-preference", themePreference);
          localStorage.setItem("coresome-theme", resolvedTheme);
        } catch (_) {
          // Theme storage is visual only and never gates authorization.
        }
        window.location.replace(payload.next);
        return;
      } catch (error) {
        if (!(error instanceof TypeError)) {
          networkError = error;
          break;
        }
        networkError = error;
        await new Promise((resolve) => window.setTimeout(resolve, 400 * 2 ** attempt));
      }
    }
    status.textContent = `${networkError?.message || "Workspace access was denied."} Return to Coresome and try again.`;
  }
  void consume();
})();
