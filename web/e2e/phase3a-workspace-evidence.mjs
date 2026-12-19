import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { chromium } from "@playwright/test";

const BASE_URL = process.env.CORESOME_PHASE3A_PUBLIC_URL ?? "https://31.97.46.227:8443";
const accountFile = process.env.CORESOME_PHASE3A_ACCOUNT_A;
const screenshotDir = process.env.CORESOME_PHASE3A_SCREENSHOT_DIR ?? "screenshots/phase3a";
const workDir = process.env.CORESOME_PHASE3A_WORKDIR ?? "/tmp/coresome-phase3a-workspace-evidence";
if (!accountFile) throw new Error("Set CORESOME_PHASE3A_ACCOUNT_A");
const account = JSON.parse(fs.readFileSync(accountFile, "utf8"));
fs.mkdirSync(screenshotDir, { recursive: true, mode: 0o700 });
fs.mkdirSync(workDir, { recursive: true, mode: 0o700 });

async function sessionFetch(page, pathname, options = {}) {
  return page.evaluate(async ({ pathname, options }) => {
    const csrf = document.cookie
      .split(";")
      .map((part) => part.trim())
      .find((part) => part.startsWith("coresome_csrf="))
      ?.split("=")
      .slice(1)
      .join("=") ?? "";
    const response = await fetch(pathname, {
      ...options,
      credentials: "same-origin",
      headers: {
        ...(options.body ? { "Content-Type": "application/json" } : {}),
        ...(options.headers ?? {}),
        ...(options.method && options.method !== "GET"
          ? { "X-CSRF-Token": decodeURIComponent(csrf) }
          : {}),
      },
      body: options.body ? JSON.stringify(options.body) : undefined,
    });
    return { status: response.status, payload: await response.json().catch(() => ({})) };
  }, { pathname, options });
}

async function waitReady(page, deploymentId) {
  const deadline = Date.now() + 240_000;
  while (Date.now() < deadline) {
    const current = await sessionFetch(page, `/api/v1/instances/${deploymentId}`);
    if (current.status === 200 && current.payload.status === "READY") return current.payload;
    await page.waitForTimeout(1000);
  }
  throw new Error("workspace evidence deployment did not become READY");
}

async function forceTheme(page, theme) {
  await page.evaluate((value) => {
    document.documentElement.dataset.theme = value;
    localStorage.setItem("coresome-theme", value);
  }, theme);
  await page.waitForTimeout(120);
}

async function shot(page, name, fullPage = false) {
  await page.evaluate(() => window.scrollTo(0, 0));
  await page.screenshot({
    path: path.join(screenshotDir, `${name}.png`),
    fullPage,
    animations: "disabled",
    timeout: 20_000,
  });
}

async function openTool(page, name, prefix, deploymentId) {
  const grant = page.waitForResponse((response) => response.request().method() === "POST" && response.url().endsWith("/workspace/grants"));
  const popupPromise = page.waitForEvent("popup");
  await page.getByRole("button", { name }).click();
  const [popup, response] = await Promise.all([popupPromise, grant]);
  assert.equal(response.status(), 201);
  await popup.waitForURL((url) => url.pathname.startsWith(`/w/${deploymentId}/${prefix}`), { waitUntil: "domcontentloaded" });
  return popup;
}

const browser = await chromium.launch({
  executablePath: process.env.CORESOME_CHROME ?? "/usr/bin/google-chrome",
  headless: true,
  args: ["--no-sandbox", "--no-proxy-server"],
});
const context = await browser.newContext({ viewport: { width: 1440, height: 1000 }, acceptDownloads: true });
const page = await context.newPage();
let deploymentId = "";
try {
  await page.goto(`${BASE_URL}/login`, { waitUntil: "domcontentloaded" });
  await page.locator('input[type="email"]').fill(account.email);
  await page.locator('input[type="password"]').fill(account.password);
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await page.waitForURL("**/dashboard**");

  const offers = (await (await fetch(`${BASE_URL}/api/v1/public/offers`)).json()).offers;
  const offer = offers.find((item) => item.model === "NVIDIA GeForce RTX 4080" && item.deployable);
  assert.ok(offer, "RTX 4080 offer is unavailable");
  const quote = await (await fetch(`${BASE_URL}/api/v1/public/pricing/quote?offer_id=${encodeURIComponent(offer.id)}&template_id=pytorch-cuda&gpu_count=1&storage_gb=20`)).json();
  const created = await sessionFetch(page, "/api/v1/instances", {
    method: "POST",
    headers: { "Idempotency-Key": `phase3a-evidence-${Date.now()}` },
    body: {
      name: `phase3a-evidence-${Date.now()}`,
      offer_id: offer.id,
      template_id: "pytorch-cuda",
      gpu_count: 1,
      storage_gb: 20,
      ssh_key_id: "",
      expected_pricing_version: quote.pricing_version,
      expected_policy_version: quote.policy_version,
      expected_hourly_usd: quote.totals.per_hour_usd,
      env: {},
    },
  });
  assert.equal(created.status, 202);
  deploymentId = created.payload.id;
  await waitReady(page, deploymentId);
  await page.goto(`${BASE_URL}/dashboard/instances/${deploymentId}`, { waitUntil: "domcontentloaded" });
  await page.locator(".workspace-card").waitFor();

  await forceTheme(page, "dark");
  await shot(page, "live-instance-dark-1440");
  await forceTheme(page, "light");
  await shot(page, "live-instance-light-1440");
  await page.setViewportSize({ width: 390, height: 844 });
  await forceTheme(page, "dark");
  await shot(page, "live-instance-dark-390");
  await page.setViewportSize({ width: 1440, height: 1000 });

  const terminal = await openTool(page, /Open Terminal/, "terminal", deploymentId);
  await terminal.locator(".connection-state.connected").waitFor({ timeout: 30_000 });
  await terminal.waitForTimeout(1800);
  const input = terminal.locator(".terminal-pane.active .xterm-helper-textarea");
  await input.focus();
  await terminal.keyboard.insertText("python3 -c \"import torch; print('CUDA devices:', torch.cuda.device_count(), 'PyTorch:', torch.__version__)\"");
  await terminal.keyboard.press("Enter");
  const outputDeadline = Date.now() + 30_000;
  let terminalOutput = "";
  while (Date.now() < outputDeadline) {
    terminalOutput = await terminal.locator(".terminal-pane.active .xterm-rows").innerText().catch(() => "");
    if (/CUDA devices:\s*1/.test(terminalOutput)) break;
    await terminal.waitForTimeout(250);
  }
  assert.match(terminalOutput, /CUDA devices:\s*1/);
  await terminal.waitForTimeout(300);
  await forceTheme(terminal, "dark");
  await shot(terminal, "web-terminal-dark-1440");
  await forceTheme(terminal, "light");
  await shot(terminal, "web-terminal-light-1440");
  await terminal.setViewportSize({ width: 390, height: 844 });
  await forceTheme(terminal, "dark");
  await shot(terminal, "web-terminal-dark-390");
  await terminal.close();

  const files = await openTool(page, /File Manager/, "files", deploymentId);
  await files.getByRole("heading", { name: "File Manager" }).waitFor();
  await files.locator(".storage-meter").waitFor({ timeout: 30_000 });
  const evidenceFile = path.join(workDir, "phase3a-evidence.txt");
  fs.writeFileSync(evidenceFile, "Coresome Phase 3A live workspace evidence\n", { mode: 0o600 });
  await files.locator('input[type="file"]').setInputFiles(evidenceFile);
  const row = files.locator(".transfer-row", { hasText: "phase3a-evidence.txt" });
  await row.waitFor();
  await row.getByText("Upload complete").waitFor({ timeout: 60_000 });
  await files.reload({ waitUntil: "domcontentloaded" });
  await files.getByText("phase3a-evidence.txt").first().waitFor();
  await forceTheme(files, "dark");
  await shot(files, "file-manager-dark-1440");
  await forceTheme(files, "light");
  await shot(files, "file-manager-light-1440");
  await files.setViewportSize({ width: 390, height: 844 });
  await forceTheme(files, "dark");
  await shot(files, "file-manager-dark-390");
  await forceTheme(files, "light");
  await shot(files, "file-manager-light-390");
  await files.close();

  await page.goto(`${BASE_URL}/dashboard/instances/${deploymentId}`, { waitUntil: "domcontentloaded" });
  await page.getByRole("tab", { name: "Monitoring" }).click();
  await page.locator(".monitoring-panel").waitFor();
  await forceTheme(page, "dark");
  await shot(page, "monitoring-dark-1440");
  await forceTheme(page, "light");
  await shot(page, "monitoring-light-1440");

  await page.getByRole("button", { name: "Terminate", exact: true }).click();
  await page.locator(".confirm-check input").check();
  await page.locator("#terminate-name").fill(await page.locator(".instance-title-row h1").innerText());
  await page.getByRole("button", { name: "Terminate permanently" }).click();
  const deadline = Date.now() + 180_000;
  while (Date.now() < deadline) {
    const current = await sessionFetch(page, `/api/v1/instances/${deploymentId}`);
    if (current.status === 200 && current.payload.status === "TERMINATED") {
      deploymentId = "";
      break;
    }
    await page.waitForTimeout(1000);
  }
  assert.equal(deploymentId, "", "workspace evidence instance was not cleaned up");
  console.log("PHASE3A_WORKSPACE_EVIDENCE_OK");
} finally {
  if (deploymentId) {
    await sessionFetch(page, `/api/v1/instances/${deploymentId}/terminate`, {
      method: "POST",
      body: { acknowledge_data_loss: true },
    }).catch(() => undefined);
  }
  await context.close();
  await browser.close();
}
