import assert from "node:assert/strict";
import crypto from "node:crypto";
import fs from "node:fs";
import path from "node:path";
import { execFileSync } from "node:child_process";
import { chromium } from "@playwright/test";

const COMMERCIAL_URL = (
  process.env.CORESOME_PHASE3B_COMMERCIAL_URL ?? "https://31.97.46.227:8443"
).replace(/\/$/, "");
const accountPath = process.env.CORESOME_PHASE3B_ACCOUNT_A;
const accountBPath = process.env.CORESOME_PHASE3B_ACCOUNT_B;
const workDir = process.env.CORESOME_PHASE3B_WORKDIR;
const screenshotDir = process.env.CORESOME_PHASE3B_SCREENSHOT_DIR;
const tunnelHost = process.env.CORESOME_PHASE3B_TUNNEL_HOST ?? "";
const selectedScenarios = (process.env.CORESOME_PHASE3B_SCENARIOS ?? "image,video,ollama")
  .split(",")
  .map((item) => item.trim())
  .filter(Boolean);
const selectedScopes = (process.env.CORESOME_PHASE3B_SCOPES ?? "4080")
  .split(",")
  .map((item) => item.trim())
  .filter(Boolean);
const runUiFirst = process.env.CORESOME_PHASE3B_UI_FIRST === "1";
if (!accountPath || !workDir) {
  throw new Error("Set CORESOME_PHASE3B_ACCOUNT_A and CORESOME_PHASE3B_WORKDIR");
}
const accountA = JSON.parse(fs.readFileSync(accountPath, "utf8"));
const accountB = accountBPath ? JSON.parse(fs.readFileSync(accountBPath, "utf8")) : null;
fs.mkdirSync(workDir, { recursive: true, mode: 0o700 });
if (screenshotDir) fs.mkdirSync(screenshotDir, { recursive: true, mode: 0o700 });

const scopes = {
  "4080": {
    label: "RTX 4080 · Rig 1",
    model: "NVIDIA GeForce RTX 4080",
    location: "Bistrița, Romania",
    rig: "rig1",
  },
  "4080-super": {
    label: "RTX 4080 SUPER · Rig 1",
    model: "NVIDIA GeForce RTX 4080 SUPER",
    location: "Bistrița, Romania",
    rig: "rig1",
  },
  "4090": {
    label: "RTX 4090 · Rig 2",
    model: "NVIDIA GeForce RTX 4090",
    location: "Bistrița, Romania",
    rig: "rig2",
  },
  "5080-rig3": {
    label: "RTX 5080 · Rig 3",
    model: "NVIDIA GeForce RTX 5080",
    location: "Bistrița, Romania",
    rig: "rig3",
  },
  "5080-rig4": {
    label: "RTX 5080 · Rig 4",
    model: "NVIDIA GeForce RTX 5080",
    location: "Năsăud, Romania",
    rig: "rig4",
  },
};

const rigSsh = {
  rig1: {
    host: process.env.CORESOME_RIG1_HOST ?? "100.121.132.6",
    user: process.env.CORESOME_RIG1_USER ?? "paul-ioan-somesan-rig-ai-1",
  },
  rig2: { local: true },
  rig3: {
    host: process.env.CORESOME_RIG3_HOST ?? "100.123.210.104",
    user: process.env.CORESOME_RIG3_USER ?? "paul-ioan-somesan-rig-ai-3",
  },
  rig4: {
    host: process.env.CORESOME_RIG4_HOST ?? "100.80.13.40",
    user: process.env.CORESOME_RIG4_USER ?? "paul-ioan-somesan-rig-ai-4",
  },
};
const rigKey = process.env.CORESOME_RIG_SSH_KEY ?? `${process.env.HOME}/.ssh/pcg-rig-audit-ed25519`;

function sha256File(filename) {
  return crypto.createHash("sha256").update(fs.readFileSync(filename)).digest("hex");
}

function rigDocker(rig, args) {
  const target = rigSsh[rig];
  if (!target) throw new Error(`unknown rig ${rig}`);
  if (target.local) {
    return execFileSync("sudo", ["-n", "docker", ...args], {
      encoding: "utf8",
      timeout: 120_000,
    }).trim();
  }
  return execFileSync(
    "ssh",
    [
      "-n",
      "-o", "BatchMode=yes",
      "-o", "StrictHostKeyChecking=yes",
      "-i", rigKey,
      `${target.user}@${target.host}`,
      "sudo -n docker " + args.map((item) => `'${String(item).replaceAll("'", "'\\''")}'`).join(" "),
    ],
    { encoding: "utf8", timeout: 120_000 },
  ).trim();
}

function instanceContainer(rig) {
  const rows = rigDocker(rig, [
    "ps", "--filter", "label=coresome.managed=true", "--filter", "label=coresome.kind=instance",
    "--format", "{{.ID}} {{.Names}}",
  ]).split("\n").filter(Boolean);
  if (rows.length !== 1) {
    throw new Error(`expected exactly one application container on ${rig}, found ${rows.length}`);
  }
  return rows[0].split(/\s+/, 2)[0];
}

function gpuProbe(rig, kind) {
  const container = instanceContainer(rig);
  const devices = rigDocker(rig, [
    "exec", container, "nvidia-smi", "--query-gpu=name,memory.used,memory.total,utilization.gpu",
    "--format=csv,noheader",
  ]).split("\n").filter(Boolean);
  assert.equal(devices.length, 1, "application container must see exactly one allocated GPU");
  const processes = rigDocker(rig, [
    "exec", container, "nvidia-smi", "--query-compute-apps=pid,process_name,used_memory",
    "--format=csv,noheader",
  ]).split("\n").filter(Boolean);
  let ollamaProcessors = null;
  let ollamaModels = null;
  if (kind === "ollama") {
    ollamaProcessors = rigDocker(rig, ["exec", container, "ollama", "ps"]);
    ollamaModels = rigDocker(rig, ["exec", container, "ollama", "list"]);
  }
  const storagePath = kind === "ollama" ? "/workspace/ollama/models" : "/workspace/ComfyUI/models";
  const modelStorageBytes = Number(
    rigDocker(rig, ["exec", container, "du", "-sb", storagePath]).split(/\s+/)[0] || 0,
  );
  return {
    container,
    devices,
    processes,
    model_storage_bytes: modelStorageBytes,
    ollama_processors: ollamaProcessors,
    ollama_models: ollamaModels,
  };
}

function parsePngSize(filename) {
  const buffer = fs.readFileSync(filename);
  if (buffer.length < 24 || buffer.subarray(0, 8).toString("hex") !== "89504e470d0a1a0a") return null;
  return { width: buffer.readUInt32BE(16), height: buffer.readUInt32BE(20) };
}

function parseWebm(filename) {
  const buffer = fs.readFileSync(filename);
  return { bytes: buffer.length, ebml: buffer.length >= 4 && buffer.subarray(0, 4).toString("hex") === "1a45dfa3" };
}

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
          ...(options.body && typeof options.body !== "string"
            ? { "Content-Type": "application/json" }
            : {}),
          ...(options.headers ?? {}),
          ...(options.method && options.method !== "GET"
            ? { "X-CSRF-Token": decodeURIComponent(csrf) }
            : {}),
        },
        body: options.body && typeof options.body !== "string" ? JSON.stringify(options.body) : options.body,
      });
      const payload = await response.json().catch(() => ({}));
      return { status: response.status, payload };
    },
    { pathname, options },
  );
}

async function login(page, account) {
  await page.context().clearCookies();
  await page.goto(`${COMMERCIAL_URL}/login`, { waitUntil: "domcontentloaded", timeout: 30_000 });
  await page.locator('input[type="email"]').fill(account.email);
  await page.locator('input[type="password"]').fill(account.password);
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await page.waitForURL("**/dashboard**", { timeout: 30_000 });
}

async function waitStatus(page, deploymentId, accepted, timeoutMs = 1_800_000) {
  const deadline = Date.now() + timeoutMs;
  let last = null;
  while (Date.now() < deadline) {
    const current = await sessionFetch(page, `/api/v1/instances/${encodeURIComponent(deploymentId)}`);
    if (current.status === 200) {
      last = current.payload;
      if (accepted.includes(last.status)) return last;
      if (last.status === "FAILED") {
        throw new Error(`deployment failed: ${last.status_reason || "unknown provisioning error"}`);
      }
    }
    await page.waitForTimeout(1000);
  }
  throw new Error(`status timeout for ${deploymentId}: ${last?.status ?? "unknown"}`);
}

async function publicOffers() {
  const response = await fetch(`${COMMERCIAL_URL}/api/v1/public/offers`);
  assert.equal(response.status, 200);
  return (await response.json()).offers;
}

async function quoteFor(offerId, templateId, gpuCount, storageGb) {
  const url = `${COMMERCIAL_URL}/api/v1/public/pricing/quote?offer_id=${encodeURIComponent(offerId)}&template_id=${encodeURIComponent(templateId)}&gpu_count=${gpuCount}&storage_gb=${storageGb}`;
  const response = await fetch(url);
  const body = await response.json();
  assert.equal(response.status, 200, `quote failed: ${JSON.stringify(body)}`);
  return body;
}

async function deployViaApi(page, templateId, offer, storageGb) {
  const quote = await quoteFor(offer.id, templateId, 1, storageGb);
  const response = await sessionFetch(page, "/api/v1/instances", {
    method: "POST",
    headers: { "Idempotency-Key": `phase3b-${crypto.randomUUID()}` },
    body: {
      name: `phase3b-${templateId}-${Date.now()}`,
      offer_id: offer.id,
      template_id: templateId,
      gpu_count: 1,
      storage_gb: storageGb,
      ssh_key_id: "",
      expected_pricing_version: quote.pricing_version,
      expected_policy_version: quote.policy_version,
      expected_hourly_usd: quote.totals.per_hour_usd,
      confirm_price_change: false,
      env: {},
    },
  });
  assert.equal(response.status, 202, `deployment failed: ${JSON.stringify(response.payload)}`);
  return { deploymentId: response.payload.id, quote };
}

async function deployViaApplicationWizard(page, appId, offer, screenshotPrefix) {
  await page.goto(`${COMMERCIAL_URL}/apps/deploy?app=${encodeURIComponent(appId)}`, {
    waitUntil: "domcontentloaded",
  });
  await page.getByRole("button", { name: "Continue" }).waitFor({ timeout: 30_000 });
  await page.getByText("Recommended", { exact: true }).waitFor({ timeout: 30_000 });
  if (screenshotDir) await page.screenshot({ path: path.join(screenshotDir, `${screenshotPrefix}-gpu.png`), fullPage: true });
  await page.getByRole("button", { name: "Continue" }).click();
  await page.getByRole("heading", { name: "Choose a model or workflow" }).waitFor();
  await page.getByRole("button", { name: "Continue" }).click();
  await page.getByRole("heading", { name: "Local encrypted storage" }).waitFor();
  await page.locator("#app-storage").waitFor({ timeout: 30_000 });
  await page.getByRole("button", { name: "Continue" }).click();
  await page.getByRole("heading", { name: "Review and deploy" }).waitFor();
  await page.locator("#app-instance-name").fill(`phase3b-ui-${appId}-${Date.now()}`);
  await page.getByText("No personal SSH key is needed").waitFor();
  if (screenshotDir) await page.screenshot({ path: path.join(screenshotDir, `${screenshotPrefix}-review.png`), fullPage: true });
  const deployResponse = page.waitForResponse(
    (response) => response.url().endsWith("/api/v1/instances") && response.request().method() === "POST",
  );
  await page.getByRole("button", { name: /Deploy application/ }).click();
  const response = await deployResponse;
  assert.equal(response.status(), 202);
  const deployed = await response.json();
  await page.waitForURL(/\/dashboard\/instances\/dep-/, { timeout: 30_000 });
  return deployed.id;
}

async function grantApplication(page, deploymentId) {
  const response = await sessionFetch(
    page,
    `/api/v1/instances/${encodeURIComponent(deploymentId)}/workspace/grants`,
    { method: "POST", body: { tool: "application" } },
  );
  assert.equal(response.status, 201, `application grant failed: ${JSON.stringify(response.payload)}`);
  assert.equal(response.payload.single_use, true);
  return response.payload.connect_url;
}

async function openApplication(context, connectUrl) {
  const app = await context.newPage();
  await app.goto(connectUrl, { waitUntil: "domcontentloaded", timeout: 30_000 });
  await app.waitForURL(/\/workspace\/[0-9a-f]{32}\/?$/, { timeout: 30_000 });
  assert.equal(new URL(app.url()).hash, "", "one-time connect code must not remain in the URL");
  await app.locator("#status.ok").waitFor({ timeout: 60_000 });
  await app.getByText("Application ready", { exact: true }).waitFor();
  return app;
}

async function downloadModel(app, modelName, timeoutMs = 1_800_000) {
  const card = app.locator(".model").filter({ hasText: modelName });
  await card.waitFor({ timeout: 30_000 });
  const button = card.getByRole("button", { name: /Download model|Resume download|Retry download/ });
  const started = Date.now();
  if (await button.count()) {
    await button.click();
    await card.getByText(/Downloading|Verifying/).waitFor({ timeout: 30_000 }).catch(() => {});
  }
  await card.getByText("Ready to use", { exact: true }).waitFor({ timeout: timeoutMs });
  const meta = await card.locator(".model-meta").innerText();
  return { meta, seconds: Math.round((Date.now() - started) / 100) / 10 };
}

async function waitNewImage(app, previousSrc = null, expectedWidth = null, timeoutMs = 1_800_000) {
  await app.waitForFunction(
    ({ previousSrc, expectedWidth }) => {
      const image = document.querySelector(".result-media img");
      return Boolean(
        image &&
        image.complete &&
        image.naturalWidth > 0 &&
        image.src !== previousSrc &&
        (!expectedWidth || image.naturalWidth === expectedWidth),
      );
    },
    { previousSrc, expectedWidth },
    { timeout: timeoutMs },
  );
  return app.locator(".result-media img").getAttribute("src");
}

async function saveDownload(app, target) {
  const [download] = await Promise.all([
    app.waitForEvent("download", { timeout: 60_000 }),
    app.getByRole("link", { name: "Download result" }).click(),
  ]);
  await download.saveAs(target);
  return target;
}

async function captureApplication(app, prefix) {
  if (!screenshotDir || !prefix) return;
  await app.setViewportSize({ width: 1440, height: 1000 });
  if (await app.locator("html").getAttribute("data-theme") !== "dark") {
    await app.locator("#theme-toggle").click();
  }
  await app.screenshot({ path: path.join(screenshotDir, `${prefix}-dark-1440.png`), fullPage: true });
  await app.locator("#theme-toggle").click();
  await app.screenshot({ path: path.join(screenshotDir, `${prefix}-light-1440.png`), fullPage: true });
  await app.setViewportSize({ width: 390, height: 844 });
  await app.screenshot({ path: path.join(screenshotDir, `${prefix}-light-390.png`), fullPage: true });
  await app.locator("#theme-toggle").click();
  await app.screenshot({ path: path.join(screenshotDir, `${prefix}-dark-390.png`), fullPage: true });
  await app.setViewportSize({ width: 1440, height: 1000 });
}

async function runComfyImage(app, workPrefix, record, appScreenshotPrefix = "") {
  const downloaded = await downloadModel(app, "Stable Diffusion 1.5");
  record.model_state = downloaded.meta;
  record.model_download_s = downloaded.seconds;
  await app.locator("#comfy-workflow").selectOption("text_to_image");
  await app.locator("#comfy-prompt").fill("A cobalt blue geometric data center in soft daylight");
  await app.locator("#comfy-width").fill("256");
  await app.locator("#comfy-height").fill("256");
  await app.locator("#comfy-steps").fill("4");
  const started = Date.now();
  await app.getByRole("button", { name: "Run workflow" }).click();
  const firstSrc = await waitNewImage(app);
  record.generation_s = Math.round((Date.now() - started) / 100) / 10;
  await captureApplication(app, appScreenshotPrefix ? `${appScreenshotPrefix}-image` : "");
  const generated = await saveDownload(app, path.join(workDir, `${workPrefix}-text-to-image.png`));
  const generatedSize = parsePngSize(generated);
  assert.deepEqual(generatedSize, { width: 256, height: 256 });
  record.outputs = [{
    kind: "image",
    filename: path.basename(generated),
    bytes: fs.statSync(generated).size,
    sha256: sha256File(generated),
    ...generatedSize,
  }];

  await app.locator("#comfy-workflow").selectOption("image_to_image");
  await app.locator("#comfy-image").setInputFiles(generated);
  await app.locator("#comfy-prompt").fill("Turn the scene into a crisp editorial illustration");
  await app.locator("#comfy-width").fill("512");
  await app.locator("#comfy-height").fill("512");
  await app.locator("#comfy-denoise").fill("0.45");
  await app.locator("#comfy-steps").fill("4");
  await app.getByRole("button", { name: "Run workflow" }).click();
  const transformedSrc = await waitNewImage(app, firstSrc, 512);
  const transformed = await saveDownload(app, path.join(workDir, `${workPrefix}-image-to-image.png`));
  assert.deepEqual(parsePngSize(transformed), { width: 512, height: 512 });
  record.image_to_image = {
    bytes: fs.statSync(transformed).size,
    sha256: sha256File(transformed),
    ...parsePngSize(transformed),
  };

  await app.locator("#comfy-workflow").selectOption("upscale");
  await app.locator("#comfy-image").setInputFiles(generated);
  await app.getByRole("button", { name: "Run workflow" }).click();
  await waitNewImage(app, transformedSrc, 512);
  const upscaled = await saveDownload(app, path.join(workDir, `${workPrefix}-upscale.png`));
  assert.deepEqual(parsePngSize(upscaled), { width: 512, height: 512 });
  record.upscale = {
    bytes: fs.statSync(upscaled).size,
    sha256: sha256File(upscaled),
    ...parsePngSize(upscaled),
  };
}

async function runComfyVideo(app, workPrefix, record, appScreenshotPrefix = "") {
  const downloaded = await downloadModel(app, "Wan 2.1 T2V 1.3B");
  record.model_state = downloaded.meta;
  record.model_download_s = downloaded.seconds;
  await app.locator("#comfy-workflow").selectOption("text_to_video");
  await app.locator("#comfy-prompt").fill("A paper boat moving across a calm blue lake");
  await app.locator("#comfy-width").fill("320");
  await app.locator("#comfy-height").fill("256");
  await app.locator("#comfy-steps").fill("4");
  await app.locator("#comfy-length").selectOption("9");
  const started = Date.now();
  await app.getByRole("button", { name: "Run workflow" }).click();
  await app.locator(".result-media video").waitFor({ timeout: 1_800_000 });
  record.generation_s = Math.round((Date.now() - started) / 100) / 10;
  await captureApplication(app, appScreenshotPrefix ? `${appScreenshotPrefix}-video` : "");
  const output = await saveDownload(app, path.join(workDir, `${workPrefix}-video.webm`));
  const media = parseWebm(output);
  assert.equal(media.ebml, true, "generated output is not a WebM container");
  assert.ok(media.bytes > 1024, "generated WebM is empty");
  record.outputs = [{
    kind: "video",
    filename: path.basename(output),
    sha256: sha256File(output),
    ...media,
  }];
}

async function runOllama(app, record, appScreenshotPrefix = "") {
  const downloaded = await downloadModel(app, "Qwen 2.5 0.5B", 900_000);
  record.model_state = downloaded.meta;
  record.model_download_s = downloaded.seconds;
  await app.locator("#ollama-prompt").fill("Explain in one sentence why a GPU accelerates matrix multiplication.");
  const started = Date.now();
  await app.getByRole("button", { name: "Generate response" }).click();
  const output = app.locator("#result-panel .output");
  await output.waitFor({ timeout: 600_000 });
  await app.getByText("Response complete", { exact: true }).waitFor({ timeout: 600_000 });
  record.generation_s = Math.round((Date.now() - started) / 100) / 10;
  const text = (await output.innerText()).trim();
  assert.ok(text.length > 10, "Ollama returned no useful response");
  record.response = text;
  record.metrics_text = await app.locator(".metric").innerText();
  await captureApplication(app, appScreenshotPrefix ? `${appScreenshotPrefix}-ollama` : "");
}

async function collectMetrics(page, deploymentId) {
  let latest = null;
  for (let attempt = 0; attempt < 10; attempt += 1) {
    const response = await sessionFetch(page, `/api/v1/instances/${encodeURIComponent(deploymentId)}/metrics`);
    if (response.status === 200) {
      latest = response.payload;
      if ((latest.gpu || []).some((item) => Number(item.vram_used_mb || 0) > 0)) break;
    }
    await page.waitForTimeout(2500);
  }
  return latest;
}

function launchArgs(baseArgs) {
  const args = [...baseArgs];
  if (tunnelHost) {
    args.push(`--host-resolver-rules=MAP ${tunnelHost} 127.0.0.1`);
  }
  return args;
}

const browser = await chromium.launch({
  executablePath: process.env.CORESOME_CHROME ?? "/usr/bin/google-chrome",
  headless: true,
  args: launchArgs(["--no-sandbox", "--no-proxy-server"]),
});
const results = [];
try {
  const offers = await publicOffers();
  const context = await browser.newContext({ viewport: { width: 1440, height: 1000 } });
  const page = await context.newPage();
  await login(page, accountA);

  for (const scenario of selectedScenarios) {
    const templateId = scenario === "image" ? "comfyui-image" : scenario === "video" ? "comfyui-video" : "ollama";
    for (const scopeId of selectedScopes) {
      const scope = scopes[scopeId];
      if (!scope) throw new Error(`unknown scope ${scopeId}`);
      const offer = offers.find(
        (item) => item.model === scope.model && item.location === scope.location && item.deployable,
      );
      assert.ok(offer, `no deployable offer for ${scope.label}`);
      const record = {
        scenario,
        scope: scopeId,
        scope_label: scope.label,
        template_id: templateId,
        offer_id: offer.id,
        started_at: new Date().toISOString(),
      };
      let deploymentId = "";
      let app = null;
      let applicationUrl = "";
      try {
        const storageGb = scenario === "video" && scopeId === "4090" ? 40 : 20;
        if (runUiFirst && scenario === "image" && scopeId === selectedScopes[0]) {
          deploymentId = await deployViaApplicationWizard(
            page,
            templateId,
            offer,
            "apps-deploy-image",
          );
          record.deployment_mode = "application-first-ui";
          record.quote = (await sessionFetch(
            page,
            `/api/v1/instances/${encodeURIComponent(deploymentId)}`,
          )).payload.pricing;
        } else {
          const deployed = await deployViaApi(page, templateId, offer, storageGb);
          deploymentId = deployed.deploymentId;
          record.deployment_mode = "api";
          record.quote = deployed.quote;
        }
        record.deployment_id = deploymentId;
        let detail = await waitStatus(page, deploymentId, ["READY"]);
        assert.equal(detail.gpu.count, 1);
        assert.equal(detail.gpu.model, scope.model);
        assert.equal(detail.resources.vcpus, 8);
        assert.equal(detail.resources.storage_gb, storageGb);
        assert.equal(detail.hourly_estimate_usd, record.quote.totals.per_hour_usd);
        assert.equal(detail.workspace.personal_ssh_available, false);
        assert.equal(detail.workspace.tools.application, true);
        record.resources = detail.resources;
        record.pricing_matches_quote = true;

        if (runUiFirst && scenario === "image" && scopeId === selectedScopes[0]) {
          const grantResponse = page.waitForResponse(
            (response) => response.url().endsWith("/workspace/grants") && response.request().method() === "POST",
          );
          const popupPromise = page.waitForEvent("popup", { timeout: 30_000 });
          await page.getByRole("button", { name: /Open ComfyUI/ }).click();
          const [popup, response] = await Promise.all([popupPromise, grantResponse]);
          assert.equal(response.status(), 201);
          await popup.waitForURL(/\/workspace\/[0-9a-f]{32}\/?$/, { timeout: 30_000 });
          assert.equal(new URL(popup.url()).hash, "");
          await popup.locator("#status.ok").waitFor({ timeout: 60_000 });
          app = popup;
        } else {
          app = await openApplication(context, await grantApplication(page, deploymentId));
        }
        assert.equal(await app.locator("#app-name").innerText(), scenario === "ollama" ? "Ollama" : "ComfyUI Studio");
        applicationUrl = app.url();
        const appName = scenario === "image" ? "comfyui-image" : scenario === "video" ? "comfyui-video" : "ollama";
        if (scenario === "image") await runComfyImage(app, `${scopeId}-${scenario}`, record, appName);
        else if (scenario === "video") await runComfyVideo(app, `${scopeId}-${scenario}`, record, appName);
        else await runOllama(app, record, appName);

        record.gpu_probe = gpuProbe(scope.rig, scenario === "ollama" ? "ollama" : "comfyui");
        record.metrics = await collectMetrics(page, deploymentId);
        assert.ok(
          (record.gpu_probe.processes || []).length > 0 ||
            (record.metrics?.gpu || []).some((item) => Number(item.vram_used_mb || 0) > 0),
          "no measured GPU memory use was observed",
        );

        if (runUiFirst && scenario === "image" && scopeId === selectedScopes[0]) {
          const stop = await sessionFetch(page, `/api/v1/instances/${encodeURIComponent(deploymentId)}/stop`, { method: "POST", body: {} });
          assert.ok([202, 200].includes(stop.status));
          await waitStatus(page, deploymentId, ["STOPPED"], 300_000);
          const start = await sessionFetch(page, `/api/v1/instances/${encodeURIComponent(deploymentId)}/start`, { method: "POST", body: {} });
          assert.ok([202, 200].includes(start.status));
          await waitStatus(page, deploymentId, ["READY"], 300_000);
          const appAfterStart = await openApplication(context, await grantApplication(page, deploymentId));
          await appAfterStart.locator(".model").filter({ hasText: "Stable Diffusion 1.5" })
            .getByText("Ready to use", { exact: true })
            .waitFor({ timeout: 30_000 });
          record.workspace_persisted_across_stop_start = true;
          await appAfterStart.close();
        } else if (scenario === "video" && storageGb > 20) {
          const quote = record.quote;
          assert.equal(quote.configuration.additional_storage_gib, 20);
          assert.ok(quote.totals.per_hour_usd > 0);
          record.additional_storage_verified = true;
        }
        if (accountB && process.env.CORESOME_PHASE3B_ISOLATION === "1") {
          const otherContext = await browser.newContext({ viewport: { width: 1280, height: 900 } });
          const pageB = await otherContext.newPage();
          await login(pageB, accountB);
          const hidden = await sessionFetch(pageB, `/api/v1/instances/${encodeURIComponent(deploymentId)}`);
          assert.equal(hidden.status, 404);
          const denied = await sessionFetch(pageB, `/api/v1/instances/${encodeURIComponent(deploymentId)}/workspace/grants`, {
            method: "POST", body: { tool: "application" },
          });
          assert.equal(denied.status, 404);
          const guest = await otherContext.newPage();
          const guestResponse = await guest.goto(applicationUrl, {
            waitUntil: "domcontentloaded",
            failOnStatusCode: false,
          });
          assert.ok([401, 403].includes(guestResponse?.status() ?? 0));
          await otherContext.close();
          record.cross_account_denied = true;
        }
        await app.close();
        app = null;

        const terminated = await sessionFetch(page, `/api/v1/instances/${encodeURIComponent(deploymentId)}/terminate`, {
          method: "POST", body: { acknowledge_data_loss: true },
        });
        assert.ok([200, 202].includes(terminated.status));
        await waitStatus(page, deploymentId, ["TERMINATED"], 300_000);
        record.terminated = true;
        const revoked = await context.newPage();
        const revokedResponse = await revoked.goto(applicationUrl, {
          waitUntil: "domcontentloaded",
          failOnStatusCode: false,
        });
        assert.ok(
          [401, 403, 404].includes(revokedResponse?.status() ?? 0),
          `revoked application URL returned ${revokedResponse?.status()}`,
        );
        await revoked.close();
        record.access_revoked_after_termination = true;
        await page.waitForTimeout(2000);
        record.remaining_containers = (() => {
          try {
            return rigDocker(scope.rig, [
              "ps", "--filter", "label=coresome.managed=true", "--filter", "label=coresome.kind=instance",
              "--format", "{{.ID}}",
            ]).split("\n").filter(Boolean).length;
          } catch {
            return -1;
          }
        })();
        assert.equal(record.remaining_containers, 0);
        record.ok = true;
      } catch (error) {
        record.ok = false;
        record.error = String(error?.stack ?? error);
        if (app) await app.close().catch(() => {});
        if (deploymentId) {
          await sessionFetch(page, `/api/v1/instances/${encodeURIComponent(deploymentId)}/terminate`, {
            method: "POST", body: { acknowledge_data_loss: true },
          }).catch(() => {});
        }
        throw error;
      } finally {
        record.finished_at = new Date().toISOString();
        results.push(record);
        fs.writeFileSync(
          path.join(workDir, `${scenario}-${scopeId}-result.json`),
          JSON.stringify(record, null, 2) + "\n",
          { mode: 0o600 },
        );
      }
    }
  }
  console.log(`PHASE3B_LIVE_OK scenarios=${selectedScenarios.join(",")} scopes=${selectedScopes.join(",")}`);
} finally {
  await browser.close();
}
