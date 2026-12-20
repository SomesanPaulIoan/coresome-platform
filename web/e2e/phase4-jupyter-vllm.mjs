import assert from "node:assert/strict";
import crypto from "node:crypto";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { chromium } from "@playwright/test";

const repoRoot = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../..");
const BASE_URL = (process.env.CORESOME_PHASE4_PUBLIC_URL ?? "https://31.97.46.227:8443").replace(/\/$/, "");
const accountPath = process.env.CORESOME_PHASE4_ACCOUNT ?? "/tmp/phase3c-browser-account-a.json";
const screenshotDir = process.env.CORESOME_PHASE4_APP_SCREENSHOT_DIR ?? path.join(repoRoot, "screenshots/phase4/applications");
const outputPath = process.env.CORESOME_PHASE4_JUPYTER_VLLM_OUTPUT ?? path.join(repoRoot, "docs/evidence/phase4-jupyter-vllm-browser.json");
const account = JSON.parse(fs.readFileSync(accountPath, "utf8"));
fs.mkdirSync(screenshotDir, { recursive: true, mode: 0o700 });
fs.mkdirSync(path.dirname(outputPath), { recursive: true });

const result = {
  phase: "4-jupyter-vllm-browser",
  passed: false,
  credentials_recorded: false,
  browser_events: [],
  checks: {},
  screenshots: [],
};

async function sessionFetch(page, pathname, options = {}) {
  return page.evaluate(
    async ({ pathname, options }) => {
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
      const payload = await response.json().catch(() => ({}));
      return { status: response.status, payload };
    },
    { pathname, options },
  );
}

async function waitStatus(page, deploymentId, accepted, timeoutMs = 420_000) {
  const deadline = Date.now() + timeoutMs;
  let last = null;
  while (Date.now() < deadline) {
    let current;
    try {
      current = await sessionFetch(page, `/api/v1/instances/${encodeURIComponent(deploymentId)}`);
    } catch {
      await page.waitForTimeout(1000);
      continue;
    }
    if (current.status === 200) {
      last = current.payload;
      if (accepted.includes(last.status)) return last;
      if (last.status === "FAILED") throw new Error(`deployment failed: ${last.status_reason || "unknown"}`);
    }
    await page.waitForTimeout(1000);
  }
  throw new Error(`status timeout: ${last?.status ?? "unknown"}`);
}

async function deploy(page, { name, offerId, templateId, modelId = "", configurationId = "" }) {
  const query = new URLSearchParams({
    offer_id: offerId,
    template_id: templateId,
    gpu_count: "1",
    storage_gb: "20",
  });
  if (configurationId) query.set("model_configuration_id", configurationId);
  const quoteResponse = await fetch(`${BASE_URL}/api/v1/public/pricing/quote?${query}`);
  const quote = await quoteResponse.json();
  assert.equal(quoteResponse.status, 200, `quote failed: ${JSON.stringify(quote)}`);
  const body = {
    name,
    offer_id: offerId,
    template_id: templateId,
    gpu_count: 1,
    storage_gb: 20,
    ssh_key_id: "",
    model_id: modelId || undefined,
    model_configuration_id: configurationId || undefined,
    expected_pricing_version: quote.pricing_version,
    expected_policy_version: quote.policy_version,
    expected_hourly_usd: quote.totals.per_hour_usd,
    confirm_price_change: false,
    env: {},
  };
  const created = await sessionFetch(page, "/api/v1/instances", {
    method: "POST",
    headers: { "Idempotency-Key": `phase4-${crypto.randomUUID()}` },
    body,
  });
  assert.equal(created.status, 202, `deployment failed: ${JSON.stringify(created.payload)}`);
  return created.payload.id;
}

async function terminate(page, deploymentId) {
  const response = await sessionFetch(page, `/api/v1/instances/${encodeURIComponent(deploymentId)}/terminate`, {
    method: "POST",
    body: { acknowledge_data_loss: true },
  });
  assert.ok([200, 202, 409].includes(response.status), `terminate failed: ${response.status}`);
  await waitStatus(page, deploymentId, ["TERMINATED", "FAILED"]);
}

async function openInstance(page, deploymentId) {
  let lastError = null;
  for (let attempt = 0; attempt < 3; attempt += 1) {
    try {
      await page.goto(`${BASE_URL}/dashboard/instances/${encodeURIComponent(deploymentId)}`, {
        waitUntil: "domcontentloaded",
        timeout: 30_000,
      });
      await page.locator(".workspace-card").waitFor({ timeout: 45_000 });
      return;
    } catch (error) {
      lastError = error;
      await page.waitForTimeout(1000);
    }
  }
  throw lastError;
}

const browser = await chromium.launch({
  executablePath: process.env.CORESOME_CHROME ?? "/usr/bin/google-chrome",
  headless: true,
  args: ["--no-sandbox", "--no-proxy-server"],
});

try {
  const context = await browser.newContext({ viewport: { width: 1440, height: 1000 } });
  const page = await context.newPage();
  page.on("console", (message) => {
    if (message.type() === "error") result.browser_events.push({ kind: "console", text: message.text().slice(0, 300) });
  });
  page.on("pageerror", (error) => result.browser_events.push({ kind: "pageerror", text: String(error).slice(0, 300) }));
  page.on("response", (response) => {
    if (response.status() >= 400) result.browser_events.push({ kind: "http", status: response.status(), path: new URL(response.url()).pathname });
  });

  await page.goto(`${BASE_URL}/login`, { waitUntil: "domcontentloaded", timeout: 30_000 });
  await page.locator('input[type="email"]').fill(account.email);
  await page.locator('input[type="password"]').fill(account.password);
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await page.waitForURL("**/dashboard**", { timeout: 30_000 });
  const offers = (await (await fetch(`${BASE_URL}/api/v1/public/offers`)).json()).offers;
  const offer = offers.find((item) => item.model === "NVIDIA GeForce RTX 4090" && item.deployable && item.available_count >= 1);
  assert.ok(offer, "RTX 4090 offer is unavailable");

  let jupyterId = "";
  try {
    jupyterId = await deploy(page, {
      name: `phase4-jupyter-${Date.now()}`,
      offerId: offer.id,
      templateId: "jupyterlab",
    });
    await waitStatus(page, jupyterId, ["READY"]);
    await openInstance(page, jupyterId);
    const popupPromise = page.waitForEvent("popup", { timeout: 30_000 });
    await page.getByRole("button", { name: /Open JupyterLab/ }).click();
    const jupyter = await popupPromise;
    await jupyter.waitForURL(/\/workspace\/[0-9a-f]{32}\/?/, {
      timeout: 30_000,
      waitUntil: "domcontentloaded",
    });
    assert.equal(new URL(jupyter.url()).searchParams.has("token"), false);
    await jupyter.locator(".jp-LabShell").waitFor({ timeout: 60_000 });
    await jupyter.locator("#jupyterlab-splash").waitFor({ state: "hidden", timeout: 60_000 });
    result.checks.jupyter_browser_loaded = true;
    result.checks.jupyter_no_token_in_url = true;
    const jupyterCookies = await context.cookies(new URL(jupyter.url()).origin);
    result.checks.jupyter_session_cookie_isolated = !jupyterCookies.some((cookie) => cookie.name === "coresome_session");
    const kernelOutput = await jupyter.evaluate(async () => {
      const base = window.location.pathname.match(/^\/workspace\/[0-9a-f]{32}\//)?.[0];
      if (!base) throw new Error("Jupyter base path unavailable");
      const xsrf = document.cookie.split(";").map((part) => part.trim()).find((part) => part.startsWith("_xsrf="))?.split("=").slice(1).join("=") ?? "";
      const response = await fetch(`${base}api/kernels`, {
        credentials: "same-origin",
        method: "POST",
        headers: { "Content-Type": "application/json", ...(xsrf ? { "X-XSRFToken": decodeURIComponent(xsrf) } : {}) },
        body: JSON.stringify({ name: "python3" }),
      });
      if (!response.ok) throw new Error(`kernel create failed: ${response.status}`);
      const kernel = await response.json();
      const sessionId = crypto.randomUUID();
      const messageId = crypto.randomUUID();
      const scheme = window.location.protocol === "https:" ? "wss:" : "ws:";
      return await new Promise((resolve, reject) => {
        const socket = new WebSocket(`${scheme}//${window.location.host}${base}api/kernels/${kernel.id}/channels?session_id=${sessionId}`);
        let output = "";
        const timeout = setTimeout(() => { socket.close(); reject(new Error("kernel timeout")); }, 45_000);
        socket.onopen = () => socket.send(JSON.stringify({
          header: { msg_id: messageId, username: "phase4", session: sessionId, msg_type: "execute_request", version: "5.3", date: new Date().toISOString() },
          parent_header: {}, metadata: {},
          content: { code: "import torch; assert torch.cuda.is_available(); assert torch.cuda.device_count() == 1; print('PHASE4_JUPYTER_CUDA', torch.__version__, torch.cuda.device_count())", silent: false, store_history: false, user_expressions: {}, allow_stdin: false, stop_on_error: true },
          buffers: [], channel: "shell",
        }));
        socket.onmessage = (event) => {
          const message = JSON.parse(event.data);
          if (message.parent_header?.msg_id !== messageId) return;
          if (message.header?.msg_type === "stream") output += message.content.text;
          if (message.header?.msg_type === "execute_reply" && message.content.status === "ok") {
            clearTimeout(timeout); socket.close(); resolve(output);
          }
        };
        socket.onerror = () => reject(new Error("kernel websocket failed"));
      });
    });
    assert.match(kernelOutput, /PHASE4_JUPYTER_CUDA \S+ 1/);
    result.checks.jupyter_kernel_cuda_single_gpu = true;
    await jupyter.screenshot({ path: path.join(screenshotDir, "jupyterlab-light-1440.png"), fullPage: true });
    result.screenshots.push("jupyterlab-light-1440.png");
    await jupyter.close();
    await terminate(page, jupyterId);
    result.checks.jupyter_terminated = true;
    jupyterId = "";
  } finally {
    if (jupyterId) await terminate(page, jupyterId).catch(() => {});
  }

  let vllmId = "";
  try {
    vllmId = await deploy(page, {
      name: `phase4-vllm-${Date.now()}`,
      offerId: offer.id,
      templateId: "vllm-cuda",
      modelId: "vllm-qwen3-14b-awq",
      configurationId: "mc-phase3d-vllm-qwen3-14b-awq-rig2-4090-single",
    });
    const ready = await waitStatus(page, vllmId, ["READY"]);
    result.checks.vllm_model_configuration_selected = ready.selected_model?.id === "vllm-qwen3-14b-awq";
    await openInstance(page, vllmId);
    const terminalStack = page
      .locator(".workspace-action-stack")
      .filter({ hasText: "Open Terminal" })
      .first();
    const popupPromise = page.waitForEvent("popup", { timeout: 30_000 });
    await terminalStack
      .getByRole("button", { name: /Open in a separate window/ })
      .click();
    const terminal = await popupPromise;
    await terminal.locator(".connection-state.connected").waitFor({ timeout: 60_000 });
    const input = terminal.locator(".terminal-pane.active .xterm-helper-textarea");
    await input.focus();
    await input.pressSequentially("python3 -c \"import vllm; print('PHASE4_VLLM_VERSION', vllm.__version__)\"; echo PHASE4_VLLM_GPUS $(nvidia-smi -L | wc -l)");
    await input.press("Enter");
    const rows = terminal.locator(".xterm-rows");
    await rows.filter({ hasText: "PHASE4_VLLM_VERSION" }).waitFor({ timeout: 30_000 });
    await rows.filter({ hasText: "PHASE4_VLLM_GPUS 1" }).waitFor({ timeout: 30_000 });
    result.checks.vllm_import_in_browser_terminal = true;
    result.checks.vllm_exact_single_gpu = true;
    await terminal.screenshot({ path: path.join(screenshotDir, "vllm-terminal-light-1440.png"), fullPage: true });
    result.screenshots.push("vllm-terminal-light-1440.png");
    await terminal.close();
    await terminate(page, vllmId);
    result.checks.vllm_terminated = true;
    vllmId = "";
  } finally {
    if (vllmId) await terminate(page, vllmId).catch(() => {});
  }

  result.passed = Object.values(result.checks).every(Boolean) && result.browser_events.length === 0;
  await context.close();
} finally {
  await browser.close();
  fs.writeFileSync(outputPath, JSON.stringify(result, null, 2) + "\n", { mode: 0o600 });
}

assert.equal(result.passed, true, JSON.stringify({ checks: result.checks, browser_events: result.browser_events }));
console.log(JSON.stringify({ passed: true, checks: result.checks, output: outputPath }));
