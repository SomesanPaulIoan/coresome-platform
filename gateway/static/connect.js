(() => {
  "use strict";
  const status = document.getElementById("status");
  const code = window.location.hash.replace(/^#/, "");
  window.history.replaceState(null, "", window.location.pathname);
  if (!/^[A-Za-z0-9_-]{20,256}$/.test(code)) {
    status.textContent = "This workspace link is invalid or has expired. Return to Coresome and open the tool again.";
    return;
  }
  fetch("/session/consume", {
    method: "POST",
    credentials: "same-origin",
    headers: {
      "Content-Type": "application/json",
      "Accept": "application/json"
    },
    body: JSON.stringify({ code })
  })
    .then(async (response) => {
      const payload = await response.json().catch(() => ({}));
      if (!response.ok) {
        throw new Error(payload.message || "Workspace access was denied.");
      }
      return payload;
    })
    .then((payload) => {
      if (typeof payload.next !== "string" || !payload.next.startsWith("/")) {
        throw new Error("The workspace gateway returned an invalid destination.");
      }
      window.location.replace(payload.next);
    })
    .catch((error) => {
      status.textContent = `${error.message} Return to Coresome and try again.`;
    });
})();
