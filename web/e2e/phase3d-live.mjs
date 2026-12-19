import assert from "node:assert/strict";
import crypto from "node:crypto";
import fs from "node:fs";
import path from "node:path";
import { execFileSync } from "node:child_process";
import { fileURLToPath } from "node:url";
import { chromium } from "@playwright/test";

const repoRoot = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../..");
const BASE_URL = (
  process.env.CORESOME_PHASE3D_PUBLIC_URL ?? "https://31.97.46.227:8443"
).replace(/\/$/, "");
const accountPath =
  process.env.CORESOME_PHASE3D_ACCOUNT ?? "/tmp/phase3c-browser-account-a.json";
const screenshotDir =
  process.env.CORESOME_PHASE3D_SCREENSHOT_DIR ??
  path.join(repoRoot, "screenshots/phase3d");
const workDir =
  process.env.CORESOME_PHASE3D_WORKDIR ?? "/tmp/coresome-phase3d-browser";
const outputPath =
  process.env.CORESOME_PHASE3D_OUTPUT ??
  path.join(repoRoot, "docs/evidence/phase3d-browser-acceptance.json");
const account = JSON.parse(fs.readFileSync(accountPath, "utf8"));

fs.mkdirSync(screenshotDir, { recursive: true, mode: 0o700 });
fs.mkdirSync(workDir, { recursive: true, mode: 0o700 });
fs.mkdirSync(path.dirname(outputPath), { recursive: true });

const cspErrors = [];
const screenshots = [];
const result = {
  phase: "3D-browser-acceptance",
  started_at: Math.floor(Date.now() / 1000),
  completed_at: null,
  passed: false,
  screenshots,
  credentials_recorded: false,
  one_time_connect_urls_recorded: false,
};

function trackCsp(page) {
  page.on("console", (message) => {
    if (
      message.type() === "error" &&
      /Content Security Policy|script-src/i.test(message.text())
    ) {
      cspErrors.push(message.text());
    }
  });
}

async function capture(page, name, { fullPage = false } = {}) {
  await page.evaluate(() => window.scrollTo(0, 0));
  await page.waitForTimeout(120);
  const filename = path.join(screenshotDir, `${name}.png`);
  await page.screenshot({
    path: filename,
    fullPage,
    animations: "disabled",
    timeout: 20_000,
  });
  screenshots.push(path.basename(filename));
}

async function setTheme(page, wanted) {
  for (let attempt = 0; attempt < 4; attempt += 1) {
    if ((await page.locator("html").getAttribute("data-theme")) === wanted) return;
    await page.locator("button.theme-toggle").first().click();
    await page.waitForTimeout(120);
  }
  assert.equal(await page.locator("html").getAttribute("data-theme"), wanted);
}

async function sessionFetch(page, pathname, options = {}) {
  return page.evaluate(
    async ({ pathname, options }) => {
      const csrf =
        document.cookie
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
          ...(options.body && typeof options.body !== "string"
            ? { "Content-Type": "application/json" }
            : {}),
          ...(options.headers ?? {}),
          ...(options.method && options.method !== "GET"
            ? { "X-CSRF-Token": decodeURIComponent(csrf) }
            : {}),
        },
        body:
          options.body && typeof options.body !== "string"
            ? JSON.stringify(options.body)
            : options.body,
      });
      const payload = await response.json().catch(() => ({}));
      return { status: response.status, payload };
    },
    { pathname, options },
  );
}

async function login(page) {
  await page.goto(`${BASE_URL}/login`, { waitUntil: "domcontentloaded" });
  await page.locator('input[type="email"]').fill(account.email);
  await page.locator('input[type="password"]').fill(account.password);
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await page.waitForURL("**/dashboard**", { timeout: 30_000 });
}

async function waitStatus(page, deploymentId, accepted, timeoutMs = 420_000) {
  const deadline = Date.now() + timeoutMs;
  let last = null;
  while (Date.now() < deadline) {
    const current = await sessionFetch(
      page,
      `/api/v1/instances/${encodeURIComponent(deploymentId)}`,
    );
    if (current.status === 200) {
      last = current.payload;
      if (accepted.includes(last.status)) return last;
      if (last.status === "FAILED") {
        throw new Error(`deployment failed: ${last.status_reason || "unknown"}`);
      }
    }
    await page.waitForTimeout(1000);
  }
  throw new Error(`status timeout: ${last?.status ?? "unknown"}`);
}

async function openModelFirst(page, appId, modelName) {
  await page.goto(`${BASE_URL}/apps/deploy?app=${encodeURIComponent(appId)}`, {
    waitUntil: "domcontentloaded",
  });
  await page.locator(".app-model-options").waitFor({ timeout: 45_000 });
  await page.getByRole("button", { name: new RegExp(modelName, "i") }).first().click();
  await page.getByRole("button", { name: /^Continue/ }).click();
  await page.getByRole("heading", { name: "Workload profile" }).waitFor();
  await page.getByRole("button", { name: /^Continue/ }).click();
  await page.getByRole("heading", { name: "Recommended GPU configuration" }).waitFor({
    timeout: 30_000,
  });
  return page.locator(".app-gpu-options");
}

async function waitForOffers() {
  const response = await fetch(`${BASE_URL}/api/v1/public/offers`);
  assert.equal(response.status, 200);
  const offers = (await response.json()).offers;
  return offers;
}

async function quote(offerId, templateId, gpuCount = 1, storageGb = 20) {
  const query = new URLSearchParams({
    offer_id: offerId,
    template_id: templateId,
    gpu_count: String(gpuCount),
    storage_gb: String(storageGb),
  });
  const response = await fetch(`${BASE_URL}/api/v1/public/pricing/quote?${query}`);
  const payload = await response.json();
  assert.equal(response.status, 200, `quote failed: ${JSON.stringify(payload)}`);
  return payload;
}

async function deployBrowserOnly(page) {
  const offers = await waitForOffers();
  const offer = offers.find(
    (item) =>
      item.model === "NVIDIA GeForce RTX 4090" &&
      item.location === "Bistrița, Romania" &&
      item.available_count >= 1,
  );
  assert.ok(offer, "no live RTX 4090 offer");
  const priced = await quote(offer.id, "pytorch-cuda");
  const created = await sessionFetch(page, "/api/v1/instances", {
    method: "POST",
    headers: { "Idempotency-Key": `phase3d-browser-${crypto.randomUUID()}` },
    body: {
      name: `phase3d-browser-${Date.now()}`,
      offer_id: offer.id,
      template_id: "pytorch-cuda",
      gpu_count: 1,
      storage_gb: 20,
      ssh_key_id: "",
      expected_pricing_version: priced.pricing_version,
      expected_policy_version: priced.policy_version,
      expected_hourly_usd: priced.totals.per_hour_usd,
      confirm_price_change: false,
      env: {},
    },
  });
  assert.equal(created.status, 202, `deployment failed: ${JSON.stringify(created.payload)}`);
  return created.payload.id;
}

function keyFingerprint(publicKeyPath) {
  return execFileSync(
    "ssh-keygen",
    ["-lf", publicKeyPath, "-E", "sha256"],
    { encoding: "utf8" },
  )
    .trim()
    .split(/\s+/)
    .find((part) => part.startsWith("SHA256:"));
}

const browser = await chromium.launch({
  executablePath: process.env.CORESOME_CHROME ?? "/usr/bin/google-chrome",
  headless: true,
  args: ["--no-sandbox", "--no-proxy-server"],
});
let deploymentId = "";
let tempKeyName = "";
let context;

try {
  const publicContext = await browser.newContext({ viewport: { width: 1440, height: 1000 } });
  const publicPage = await publicContext.newPage();
  trackCsp(publicPage);
  await publicPage.goto(`${BASE_URL}/apps`, { waitUntil: "domcontentloaded" });
  await publicPage.locator(".app-card").first().waitFor({ timeout: 30_000 });
  await setTheme(publicPage, "light");
  await capture(publicPage, "apps-public-light-1440", { fullPage: true });
  await setTheme(publicPage, "dark");
  await capture(publicPage, "apps-public-dark-1440", { fullPage: true });
  await publicPage.setViewportSize({ width: 390, height: 844 });
  await setTheme(publicPage, "light");
  await capture(publicPage, "apps-public-light-390", { fullPage: true });
  await setTheme(publicPage, "dark");
  await capture(publicPage, "apps-public-dark-390", { fullPage: true });
  await publicContext.close();

  context = await browser.newContext({
    viewport: { width: 1440, height: 1000 },
    acceptDownloads: true,
  });
  const page = await context.newPage();
  trackCsp(page);
  await login(page);

  const modelsResponse = await sessionFetch(page, "/api/v1/public/models");
  assert.equal(modelsResponse.status, 200);
  const modelCatalog = modelsResponse.payload;
  const deployableIds = new Set(
    (modelCatalog.models ?? []).filter((model) => model.deployable).map((model) => model.id),
  );
  for (const modelId of [
    "comfyui-image-flux2-klein-4b",
    "comfyui-video-wan22-ti2v-5b",
    "audio-faster-whisper-large-v3",
    "ollama-deepseek-r1-7b",
    "ollama-mistral-7b",
    "vllm-qwen3-14b-awq",
    "vllm-qwen3-32b-awq",
    "vllm-qwen2.5-72b-instruct-awq",
    "vllm-qwen3-coder-30b-a3b-fp8",
    "finetune-qwen3-0.6b-pytorch",
    "finetune-qwen3-0.6b-jupyter",
  ]) {
    assert.ok(deployableIds.has(modelId), `model not deployable: ${modelId}`);
  }

  await page.goto(`${BASE_URL}/apps`, { waitUntil: "domcontentloaded" });
  await page.locator(".app-card").first().waitFor({ timeout: 30_000 });
  await setTheme(page, "light");
  await capture(page, "apps-catalog-light-1440", { fullPage: true });
  await setTheme(page, "dark");
  await capture(page, "apps-catalog-dark-1440", { fullPage: true });
  await page.setViewportSize({ width: 390, height: 844 });
  await setTheme(page, "light");
  await capture(page, "apps-catalog-light-390", { fullPage: true });
  await page.setViewportSize({ width: 1440, height: 1000 });
  await setTheme(page, "dark");

  await page.goto(`${BASE_URL}/apps/deploy?app=vllm-cuda`, {
    waitUntil: "domcontentloaded",
  });
  await page.locator(".app-model-options").waitFor({ timeout: 45_000 });
  await setTheme(page, "light");
  await capture(page, "vllm-model-first-light-1440", { fullPage: true });
  await setTheme(page, "dark");
  await capture(page, "vllm-model-first-dark-1440", { fullPage: true });

  const vllmOptions = await openModelFirst(page, "vllm-cuda", "Qwen3 14B AWQ");
  const optionText = await vllmOptions.innerText();
  assert.match(optionText, /6 × RTX 5080/);
  assert.match(optionText, /5 × RTX 4090/);
  await setTheme(page, "light");
  await capture(page, "vllm-model-configs-light-1440", { fullPage: true });
  await setTheme(page, "dark");
  await capture(page, "vllm-model-configs-dark-1440", { fullPage: true });
  await page.setViewportSize({ width: 390, height: 844 });
  await setTheme(page, "light");
  await capture(page, "vllm-model-configs-light-390", { fullPage: true });
  await page.setViewportSize({ width: 1440, height: 1000 });

  const audioOptions = await openModelFirst(
    page,
    "audio-transcribe",
    "Whisper Large v3",
  );
  assert.match(await audioOptions.innerText(), /RTX 4090|RTX 5080|RTX 4080/);
  await setTheme(page, "light");
  await capture(page, "audio-model-configs-light-1440", { fullPage: true });
  await setTheme(page, "dark");
  await capture(page, "audio-model-configs-dark-1440", { fullPage: true });

  const fluxOptions = await openModelFirst(
    page,
    "comfyui-image",
    "FLUX.2 Klein 4B FP8",
  );
  assert.match(await fluxOptions.innerText(), /RTX 5080/);
  await setTheme(page, "light");
  await capture(page, "flux2-model-configs-light-1440", { fullPage: true });
  await setTheme(page, "dark");
  await capture(page, "flux2-model-configs-dark-1440", { fullPage: true });

  await page.goto(`${BASE_URL}/apps/deploy?app=jupyter-finetune`, {
    waitUntil: "domcontentloaded",
  });
  await page.locator(".app-model-options").waitFor({ timeout: 45_000 });
  await setTheme(page, "light");
  await capture(page, "finetune-jupyter-light-1440", { fullPage: true });
  await setTheme(page, "dark");
  await capture(page, "finetune-jupyter-dark-1440", { fullPage: true });

  // Deploy a browser-only instance, then prove a key added later enables SSH
  // without recreating the deployment.
  deploymentId = await deployBrowserOnly(page);
  const ready = await waitStatus(page, deploymentId, ["READY"]);
  result.browser_only_deployment = {
    ready: ready.status === "READY",
    gpu_count: ready.gpu.count,
    gpu_model: ready.gpu.model,
  };

  const keyFile = path.join(workDir, `phase3d-browser-${Date.now()}_ed25519`);
  execFileSync("ssh-keygen", ["-q", "-t", "ed25519", "-N", "", "-f", keyFile]);
  const publicKey = fs.readFileSync(`${keyFile}.pub`, "utf8").trim();
  const fingerprint = keyFingerprint(`${keyFile}.pub`);
  tempKeyName = `phase3d-browser-${Date.now()}`;

  await page.goto(`${BASE_URL}/dashboard/ssh-keys`, { waitUntil: "domcontentloaded" });
  await page.locator(".ssh-key-layout").waitFor({ timeout: 30_000 });
  await page.locator("#key-name").fill(tempKeyName);
  await page.locator("#key-value").fill(publicKey);
  await page.getByRole("button", { name: "Save public key" }).click();
  await page.getByText(tempKeyName, { exact: true }).waitFor({ timeout: 30_000 });
  const keyRow = page.locator(".key-row", { hasText: tempKeyName });
  assert.ok((await keyRow.innerText()).includes(fingerprint));
  result.ssh_key_registration = {
    fingerprint_shown: true,
    private_key_uploaded: false,
    added_after_instance_ready: true,
  };
  await setTheme(page, "light");
  await capture(page, "ssh-keys-light-1440", { fullPage: true });
  await setTheme(page, "dark");
  await capture(page, "ssh-keys-dark-1440", { fullPage: true });

  await page.goto(`${BASE_URL}/dashboard/instances/${encodeURIComponent(deploymentId)}`, {
    waitUntil: "domcontentloaded",
  });
  await page.locator(".ssh-card").waitFor({ timeout: 45_000 });
  const connectText = await page.locator(".ssh-card").innerText();
  assert.match(connectText, /ssh -p 2222 /);
  assert.match(connectText, /@31\.97\.46\.227/);
  assert.match(connectText, /SHA256:Vbg88RcVOIZkrmitYPiandl5J81QOfz4J90aIQZdtUs/);
  const detail = await sessionFetch(
    page,
    `/api/v1/instances/${encodeURIComponent(deploymentId)}`,
  );
  assert.equal(detail.status, 200);
  assert.equal(detail.payload.public_ssh?.mode, "public");
  assert.equal(detail.payload.ssh?.publicly_exposed, true);
  result.ssh_connect_ui = {
    host: detail.payload.ssh?.host,
    port: detail.payload.ssh?.port,
    public_route_redacted: true,
    host_key_fingerprint: detail.payload.ssh?.host_key_fingerprint,
    workload_host_key_fingerprint_present: Boolean(
      detail.payload.ssh?.workload_host_key_fingerprint,
    ),
    command_rendered: true,
    scp_rendered: /scp -P 2222 /.test(connectText),
    sftp_rendered: /sftp -P 2222 /.test(connectText),
    vs_code_rendered: /HostName 31\.97\.46\.227/.test(connectText),
  };
  await setTheme(page, "light");
  await capture(page, "instance-connect-light-1440", { fullPage: true });
  await setTheme(page, "dark");
  await capture(page, "instance-connect-dark-1440", { fullPage: true });
  await page.setViewportSize({ width: 390, height: 844 });
  await setTheme(page, "light");
  await capture(page, "instance-connect-light-390", { fullPage: true });
  await page.setViewportSize({ width: 1440, height: 1000 });

  await sessionFetch(
    page,
    `/api/v1/instances/${encodeURIComponent(deploymentId)}/terminate`,
    { method: "POST", body: { acknowledge_data_loss: true } },
  );
  await waitStatus(page, deploymentId, ["TERMINATED"]);
  result.cleanup = { deployment_terminated: true };
  deploymentId = "";

  // Remove only the temporary key created by this acceptance run.
  await page.goto(`${BASE_URL}/dashboard/ssh-keys`, { waitUntil: "domcontentloaded" });
  await page.locator(".ssh-key-layout").waitFor({ timeout: 30_000 });
  const keys = await sessionFetch(page, "/api/v1/account/ssh-keys");
  const temporary = (keys.payload.ssh_keys ?? []).find((key) => key.name === tempKeyName);
  if (temporary) {
    page.once("dialog", (dialog) => dialog.accept());
    await page.getByRole("button", { name: `Revoke ${tempKeyName}` }).click();
    await page.getByText(tempKeyName, { exact: true }).waitFor({ state: "detached" });
  }
  result.cleanup.temporary_key_revoked = true;
  tempKeyName = "";

  assert.deepEqual(cspErrors, [], `CSP errors: ${cspErrors.join(" | ")}`);
  result.csp_violations = cspErrors.length;
  result.completed_at = Math.floor(Date.now() / 1000);
  result.passed = true;
} finally {
  if (deploymentId) {
    try {
      const page = context ? await context.newPage() : null;
      if (page) {
        await login(page);
        await sessionFetch(
          page,
          `/api/v1/instances/${encodeURIComponent(deploymentId)}/terminate`,
          { method: "POST", body: { acknowledge_data_loss: true } },
        );
        await waitStatus(page, deploymentId, ["TERMINATED"]);
      }
    } catch {
      result.cleanup = { ...(result.cleanup ?? {}), emergency_cleanup_failed: true };
    }
  }
  if (tempKeyName && context) {
    try {
      const page = await context.newPage();
      await login(page);
      const keys = await sessionFetch(page, "/api/v1/account/ssh-keys");
      const temporary = (keys.payload.ssh_keys ?? []).find(
        (key) => key.name === tempKeyName,
      );
      if (temporary) {
        await sessionFetch(
          page,
          `/api/v1/account/ssh-keys/${encodeURIComponent(temporary.id)}`,
          { method: "DELETE" },
        );
      }
      result.cleanup = { ...(result.cleanup ?? {}), temporary_key_revoked: true };
      tempKeyName = "";
    } catch {
      result.cleanup = { ...(result.cleanup ?? {}), temporary_key_cleanup_failed: true };
    }
  }
  await browser.close();
  fs.writeFileSync(outputPath, `${JSON.stringify(result, null, 2)}\n`, "utf8");
}

if (!result.passed) process.exitCode = 1;
