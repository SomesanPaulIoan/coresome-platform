import fs from "node:fs";
import path from "node:path";
import { chromium } from "@playwright/test";

const base = process.env.CORESOME_E2E_URL ?? "http://100.119.169.43:8443";
const account = JSON.parse(
  fs.readFileSync(process.env.CORESOME_E2E_ACCOUNT_B, "utf8")
);
const workDir = process.env.CORESOME_PROBE_WORKDIR;
const cleanupOnly = process.env.CORESOME_PROBE_CLEANUP === "1";
const browser = await chromium.launch({
  executablePath: process.env.CORESOME_CHROME ?? "/usr/bin/google-chrome",
  headless: true,
  args: ["--no-sandbox"]
});
const context = await browser.newContext({ viewport: { width: 1440, height: 1000 } });
const page = await context.newPage();

async function sessionFetch(pathname, options = {}) {
  return page.evaluate(async ({ pathname, options }) => {
    const csrf =
      document.cookie
        .split(";")
        .map((part) => part.trim())
        .find((part) => part.startsWith("coresome_csrf="))
        ?.split("=")[1] ?? "";
    const response = await fetch(pathname, {
      ...options,
      headers: {
        ...(options.body ? { "Content-Type": "application/json" } : {}),
        ...(options.headers ?? {}),
        ...(options.method && options.method !== "GET"
          ? { "X-CSRF-Token": decodeURIComponent(csrf) }
          : {})
      },
      body: options.body ? JSON.stringify(options.body) : undefined
    });
    return { status: response.status, payload: await response.json().catch(() => ({})) };
  }, { pathname, options });
}

async function login() {
  await page.goto(`${base}/login`, { waitUntil: "domcontentloaded" });
  await page.locator('input[type="email"]').fill(account.email);
  await page.locator('input[type="password"]').fill(account.password);
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await page.waitForURL("**/dashboard**");
}

async function waitStatus(id, accepted) {
  for (let i = 0; i < 240; i += 1) {
    try {
      const result = await sessionFetch(`/api/v1/instances/${id}`);
      if (result.status === 200 && accepted.includes(result.payload.status)) {
        return result.payload;
      }
    } catch {
      // Public WAN/TLS connections can reset while the deployment transitions.
    }
    await page.waitForTimeout(1000);
  }
  throw new Error("status timeout");
}

await login();
const listed = await sessionFetch("/api/v1/instances");
if (cleanupOnly) {
  for (const item of listed.payload.instances ?? []) {
    if (!["TERMINATED", "FAILED"].includes(item.status) && item.name.startsWith("phase2c-")) {
      await sessionFetch(`/api/v1/instances/${item.id}/terminate`, {
        method: "POST",
        body: { acknowledge_data_loss: true }
      });
      await waitStatus(item.id, ["TERMINATED"]);
    }
  }
  console.log("SUSPENSION_PROBE_CLEANUP_OK");
  await browser.close();
  process.exit(0);
}
for (const item of listed.payload.instances ?? []) {
  if (
    !["TERMINATED", "FAILED"].includes(item.status) &&
    item.name.startsWith("phase2c-")
  ) {
    await sessionFetch(`/api/v1/instances/${item.id}/terminate`, {
      method: "POST",
      body: { acknowledge_data_loss: true }
    });
    await waitStatus(item.id, ["TERMINATED"]);
  }
}

let deploymentId = null;
try {
  const offers = (await (await fetch(`${base}/api/v1/public/offers`)).json()).offers;
  const offer = offers.find(
    (item) => item.model === "NVIDIA GeForce RTX 4090" && item.deployable
  );
  const quote = await sessionFetch(
    `/api/v1/public/pricing/quote?offer_id=${offer.id}&template_id=pytorch-cuda&gpu_count=1&storage_gb=20`
  );
  const deployed = await sessionFetch("/api/v1/instances", {
    method: "POST",
    headers: { "Idempotency-Key": `phase2c-suspend-${Date.now()}` },
    body: {
      name: `phase2c-suspend-${Date.now()}`,
      offer_id: offer.id,
      template_id: "pytorch-cuda",
      gpu_count: 1,
      storage_gb: 20,
      ssh_key_id: "",
      expected_pricing_version: quote.payload.pricing_version,
      expected_policy_version: quote.payload.policy_version,
      expected_hourly_usd: quote.payload.totals.per_hour_usd,
      confirm_price_change: false,
      env: {}
    }
  });
  if (deployed.status !== 202) throw new Error(JSON.stringify(deployed));
  deploymentId = deployed.payload.id;
  await waitStatus(deploymentId, ["READY"]);
  const grant = await sessionFetch(
    `/api/v1/instances/${deploymentId}/workspace/grants`,
    { method: "POST", body: { tool: "terminal" } }
  );
  if (grant.status !== 201) throw new Error(JSON.stringify(grant));
  const popup = await context.newPage();
  popup.on("console", (message) => {
    if (message.type() === "error") {
      console.error("SUSPEND_POPUP_CONSOLE", message.text());
    }
  });
  popup.on("pageerror", (error) => {
    console.error("SUSPEND_POPUP_ERROR", error.message);
  });
  await popup.goto(grant.payload.connect_url, {
    waitUntil: "domcontentloaded",
    timeout: 30_000
  });
  await popup.waitForURL((url) => url.pathname.startsWith("/w/"), {
    timeout: 30_000,
    waitUntil: "domcontentloaded"
  });
  try {
    await popup
      .locator(".connection-state.connected")
      .waitFor({ timeout: 30_000 });
  } catch (error) {
    console.error(
      "SUSPEND_POPUP_BODY",
      (await popup.locator("body").innerText()).slice(0, 1000)
    );
    throw error;
  }
  fs.writeFileSync(path.join(workDir, "terminal-ready"), "connected\n");
  await popup
    .locator(".connection-state.disconnected")
    .waitFor({ timeout: 120_000 });
  const report = {
    deployment_id: deploymentId,
    suspended_disconnect_observed: true,
    observed_at: new Date().toISOString()
  };
  fs.writeFileSync(
    path.join(workDir, "suspend-result.json"),
    JSON.stringify(report, null, 2) + "\n"
  );
  console.log(JSON.stringify(report));
} finally {
  if (deploymentId) {
    await sessionFetch(`/api/v1/instances/${deploymentId}/terminate`, {
      method: "POST",
      body: { acknowledge_data_loss: true }
    }).catch(() => undefined);
    await waitStatus(deploymentId, ["TERMINATED"], 120_000).catch(
      () => undefined
    );
  }
  await browser.close();
}
