import assert from "node:assert/strict";
import crypto from "node:crypto";
import fs from "node:fs";
import path from "node:path";
import { chromium } from "@playwright/test";

const BASE_URL =
  process.env.CORESOME_PUBLIC_ACCEPTANCE_URL ??
  "https://31.97.46.227:8443";
const JUPYTER_ORIGIN =
  process.env.CORESOME_PUBLIC_JUPYTER_ORIGIN ??
  "https://srv1988733.hstgr.cloud:9445";
const accountAFile = process.env.CORESOME_PUBLIC_ACCOUNT_A;
const accountBFile = process.env.CORESOME_PUBLIC_ACCOUNT_B;
const workDir = process.env.CORESOME_PUBLIC_WORKDIR;
const screenshotDir =
  process.env.CORESOME_PUBLIC_SCREENSHOT_DIR ??
  "screenshots/phase2c1-live";
if (!accountAFile || !accountBFile || !workDir) {
  throw new Error(
    "Set CORESOME_PUBLIC_ACCOUNT_A, CORESOME_PUBLIC_ACCOUNT_B and CORESOME_PUBLIC_WORKDIR"
  );
}
const accountA = JSON.parse(fs.readFileSync(accountAFile, "utf8"));
const accountB = JSON.parse(fs.readFileSync(accountBFile, "utf8"));
fs.mkdirSync(workDir, { recursive: true, mode: 0o700 });
fs.mkdirSync(screenshotDir, { recursive: true, mode: 0o700 });

const summary = {
  public_url: BASE_URL,
  jupyter_url: JUPYTER_ORIGIN,
  started_at: new Date().toISOString(),
  tests: {}
};

function writeWorkFile(name, contents) {
  const output = path.join(workDir, name);
  fs.writeFileSync(output, contents, { mode: 0o600 });
  return output;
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
          ...(options.body ? { "Content-Type": "application/json" } : {}),
          ...(options.headers ?? {}),
          ...(options.method && options.method !== "GET"
            ? { "X-CSRF-Token": decodeURIComponent(csrf) }
            : {})
        },
        body:
          options.body && typeof options.body !== "string"
            ? JSON.stringify(options.body)
            : options.body
      });
      const payload = await response.json().catch(() => ({}));
      return { status: response.status, payload };
    },
    { pathname, options }
  );
}

// Only use on isolated test deployments before sending shell commands.
// Never capture connect URLs, customer files, shell output or authentication forms.
async function inspectLayout(page, view) {
  if (process.env.CORESOME_UI_AUDIT !== "1") return;
  const viewport = page.viewportSize();
  for (const theme of ["light", "dark"]) {
    await page.evaluate(t => { document.documentElement.dataset.theme = t; }, theme);
    for (const width of [390, 768, 1024, 1280, 1920, 1440]) {
      await page.setViewportSize({ width, height: width === 390 ? 844 : 1000 });
      await page.waitForTimeout(200);
      const overflow = await page.evaluate(() => document.documentElement.scrollWidth - innerWidth);
      console.log("layout", view, theme, width, overflow);
      if ([390, 1440].includes(width)) {
        await page.screenshot({
          path: path.join(screenshotDir, view + "-" + width + theme + ".png"),
          fullPage: true,
          maskColor: "#080b11",
          mask: [page.locator(".xterm-screen")]
        });
      }
    }
  }
  await page.setViewportSize(viewport);
}

async function login(page, account) {
  await page.goto(`${BASE_URL}/login`, {
    waitUntil: "domcontentloaded",
    timeout: 30_000
  });
  await page.locator('input[type="email"]').fill(account.email);
  await page.locator('input[type="password"]').fill(account.password);
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await page.waitForURL("**/dashboard**", { timeout: 30_000 });
}

async function waitStatus(page, deploymentId, accepted, timeoutMs = 240_000) {
  const deadline = Date.now() + timeoutMs;
  let last = null;
  while (Date.now() < deadline) {
    let result;
    try {
      result = await sessionFetch(
        page,
        `/api/v1/instances/${encodeURIComponent(deploymentId)}`
      );
    } catch (error) {
      // Only retry the read within the original timeout. Never replay a mutation.
      if (!String(error).includes("Failed to fetch")) throw error;
      await page.waitForTimeout(1000);
      continue;
    }
    if (result.status === 200) {
      last = result.payload;
      if (accepted.includes(last.status)) return last;
    }
    await page.waitForTimeout(1000);
  }
  throw new Error(
    `status timeout for ${deploymentId}: ${last?.status ?? "unknown"}`
  );
}

async function restartAndWait(page, deploymentId) {
  await page.getByRole("button", { name: /Restart/ }).click();
  for (let attempt = 0; attempt < 60; attempt += 1) {
    const current = await sessionFetch(
      page,
      `/api/v1/instances/${encodeURIComponent(deploymentId)}`
    );
    if (current.status === 200 && current.payload.status !== "READY") break;
    await page.waitForTimeout(750);
  }
  return waitStatus(page, deploymentId, ["READY"]);
}

async function deployFromBrowser(
  page,
  offer,
  templateName,
  deploymentName,
  gpuCount
) {
  await page.goto(
    `${BASE_URL}/deploy?offer=${encodeURIComponent(offer.id)}`,
    { waitUntil: "domcontentloaded", timeout: 30_000 }
  );
  const templatesForCount = page.waitForResponse(
    (response) =>
      response.url().includes("/api/v1/public/templates") &&
      response.url().includes(`gpu_count=${gpuCount}`) &&
      response.status() === 200
  );
  const quantity = page
    .locator(".quantity-picker button")
    .filter({ hasText: new RegExp(`^${gpuCount}$`) });
  await quantity.click();
  await templatesForCount;
  await page
    .locator(".quantity-picker button.active")
    .filter({ hasText: new RegExp(`^${gpuCount}$`) })
    .waitFor();
  const templates = await sessionFetch(
    page,
    `/api/v1/public/templates?offer_id=${encodeURIComponent(
      offer.id
    )}&gpu_count=${gpuCount}`
  );
  const targetTemplate = templates.payload.templates?.find(
    (item) => item.name === templateName
  );
  assert.equal(
    targetTemplate?.deployable_for_current_account,
    true,
    `template ${templateName} rejected at ${gpuCount} GPUs: ${targetTemplate?.disabled_reason}`
  );
  await page.getByRole("button", { name: "Continue" }).click();
  const option = page
    .locator(".template-option:not([disabled])")
    .filter({ hasText: templateName });
  await option.waitFor({ timeout: 30_000 });
  await option.click();
  await page.getByRole("button", { name: "Continue" }).click();
  await page.locator(".included-package-grid").waitFor();
  await page.getByRole("button", { name: "Continue" }).click();
  await page.locator("#instance-name").fill(deploymentName);
  assert.equal(await page.locator("#instance-key").inputValue(), "browser-only");
  await page
    .getByRole("button", { name: "Deploy through scheduler" })
    .click();
  await page.waitForURL(/\/dashboard\/instances\/dep-/, { timeout: 30_000 });
  return decodeURIComponent(page.url().split("/").at(-1));
}

async function clickWorkspaceAction(page, name) {
  const grantResponse = page.waitForResponse(
    (response) =>
      response.request().method() === "POST" &&
      response.url().endsWith("/workspace/grants")
  );
  const popupPromise = page.waitForEvent("popup", { timeout: 30_000 });
  await page.getByRole("button", { name }).click();
  const [popup, response] = await Promise.all([
    popupPromise,
    grantResponse
  ]);
  assert.equal(response.status(), 201);
  const grant = await response.json();
  assert.equal(grant.single_use, true);
  return { popup, grant };
}

async function waitGatewayNavigation(popup, prefix) {
  await popup.waitForURL((url) => url.pathname.startsWith(prefix), {
    timeout: 30_000,
    waitUntil: "domcontentloaded"
  });
}

async function terminalCommand(popup, command) {
  const input = popup.locator(
    ".terminal-pane.active .xterm-helper-textarea"
  );
  await input.focus();
  await popup.keyboard.insertText(command);
  await popup.keyboard.press("Enter");
}

async function gatewayFetch(page, pathname, options = {}) {
  return page.evaluate(
    async ({ pathname, options }) => {
      const csrfCookie = document.cookie
        .split(";")
        .map((part) => part.trim())
        .find((part) => part.startsWith("coresome_csrf_"));
      const csrf = csrfCookie?.split("=").slice(1).join("=") ?? "";
      const response = await fetch(pathname, {
        ...options,
        credentials: "same-origin",
        headers: {
          ...(options.body &&
          typeof options.body !== "string" &&
          !(options.body instanceof Uint8Array)
            ? { "Content-Type": "application/json" }
            : {}),
          ...(csrf ? { "X-Coresome-CSRF": decodeURIComponent(csrf) } : {}),
          ...(options.headers ?? {})
        },
        body:
          options.body &&
          typeof options.body !== "string" &&
          !(options.body instanceof Uint8Array)
            ? JSON.stringify(options.body)
            : options.body
      });
      const contentType = response.headers.get("content-type") ?? "";
      const payload = contentType.includes("application/json")
        ? await response.json().catch(() => ({}))
        : await response.text();
      return { status: response.status, payload };
    },
    { pathname, options }
  );
}

async function waitForFile(filePage, deploymentId, filePath, timeoutMs = 45_000) {
  const deadline = Date.now() + timeoutMs;
  const parent = filePath.slice(0, filePath.lastIndexOf("/")) || "/";
  const name = filePath.slice(filePath.lastIndexOf("/") + 1);
  while (Date.now() < deadline) {
    const result = await gatewayFetch(
      filePage,
      `/w/${deploymentId}/files/api/list?path=${encodeURIComponent(parent)}`
    );
    if (
      result.status === 200 &&
      result.payload.entries?.some((entry) => entry.name === name)
    ) {
      return;
    }
    await filePage.waitForTimeout(250);
  }
  throw new Error(`file did not appear: ${filePath}`);
}

async function waitForFileText(
  filePage,
  deploymentId,
  filePath,
  predicate,
  timeoutMs = 90_000
) {
  const deadline = Date.now() + timeoutMs;
  while (Date.now() < deadline) {
    const result = await gatewayFetch(
      filePage,
      `/w/${deploymentId}/files/api/download?path=${encodeURIComponent(
        filePath
      )}`
    );
    if (result.status === 200 && predicate(String(result.payload))) return;
    await filePage.waitForTimeout(250);
  }
  throw new Error(`file content did not reach the expected state: ${filePath}`);
}

async function downloadThroughUi(filePage, filename, { timed = false } = {}) {
  const startedAt = performance.now();
  const downloadPromise = filePage.waitForEvent("download");
  await filePage
    .getByRole("button", { name: `Download ${filename}` })
    .click();
  const download = await downloadPromise;
  const output = path.join(workDir, `${crypto.randomUUID()}-${filename}`);
  await download.saveAs(output);
  return timed
    ? { path: output, duration_ms: performance.now() - startedAt }
    : output;
}

function sha256File(pathname) {
  return crypto.createHash("sha256").update(fs.readFileSync(pathname)).digest("hex");
}

const browser = await chromium.launch({
  executablePath: process.env.CORESOME_CHROME ?? "/usr/bin/google-chrome",
  headless: true,
  args: ["--no-sandbox", "--no-proxy-server"]
});
const contextA = await browser.newContext({
  viewport: { width: 1440, height: 1000 },
  acceptDownloads: true
});
const contextB = await browser.newContext({
  viewport: { width: 1440, height: 1000 },
  acceptDownloads: true
});
for (const context of [contextA, contextB]) {
  await context.addInitScript(() => {
    try {
      Object.defineProperty(window, "showSaveFilePicker", {
        value: undefined,
        configurable: true
      });
    } catch {
      // Standard attachment download remains available.
    }
  });
}
const pageA = await contextA.newPage();
const pageB = await contextB.newPage();
let deploymentA = null;
let deploymentB = null;

try {
  for (const pathname of [
    "/",
    "/gpus",
    "/pricing",
    "/docs",
    "/login",
    "/register"
  ]) {
    const response = await fetch(BASE_URL + pathname, { redirect: "manual" });
    assert.equal(response.status, 200, `${pathname} was not public`);
  }
  for (const pathname of [
    "/admin",
    "/api/v1/admin/overview",
    "/internal/v1/workspace/authorize"
  ]) {
    const response = await fetch(BASE_URL + pathname, { redirect: "manual" });
    assert.equal(response.status, 404, `${pathname} must remain private`);
  }
  const publicHtml = await (await fetch(BASE_URL + "/")).text();
  assert.match(publicHtml, /European GPU Cloud/);
  summary.tests.public_content_and_private_admin = true;

  await login(pageA, accountA);
  await login(pageB, accountB);
  const existing = await sessionFetch(pageA, "/api/v1/instances");
  for (const instance of existing.payload.instances ?? []) {
    if (
      !["TERMINATED", "FAILED"].includes(instance.status) &&
      instance.name.startsWith("phase2c1-public-")
    ) {
      await sessionFetch(
        pageA,
        `/api/v1/instances/${encodeURIComponent(instance.id)}/terminate`,
        {
          method: "POST",
          body: { acknowledge_data_loss: true }
        }
      );
      await waitStatus(pageA, instance.id, ["TERMINATED"]);
    }
  }
  const dashboardCookies = await contextA.cookies(BASE_URL);
  const sessionCookie = dashboardCookies.find(
    (cookie) => cookie.name === "coresome_session"
  );
  assert.ok(sessionCookie);
  assert.equal(sessionCookie.httpOnly, true);
  assert.equal(sessionCookie.secure, true);
  assert.equal(sessionCookie.sameSite, "Strict");
  summary.tests.public_session_cookie = {
    http_only: true,
    secure: true,
    same_site: "Strict"
  };

  const offers = (await (
    await fetch(`${BASE_URL}/api/v1/public/offers`)
  ).json()).offers;
  const offer = offers.find(
    (item) =>
      item.model === "NVIDIA GeForce RTX 5080" &&
      item.location === "Năsăud, Romania" &&
      item.deployable &&
      item.supported_gpu_counts.includes(2)
  );
  assert.ok(offer, "two-GPU Năsăud RTX 5080 offer is unavailable");

  deploymentA = await deployFromBrowser(
    pageA,
    offer,
    "PyTorch + CUDA",
    `phase2c1-public-pytorch-${Date.now()}`,
    2
  );
  summary.deployment_pytorch = deploymentA;
  const readyA = await waitStatus(pageA, deploymentA, ["READY"]);
  assert.equal(readyA.gpu.count, 2);
  assert.equal(readyA.gpu.model, "NVIDIA GeForce RTX 5080");
  assert.equal(readyA.ssh, null);
  assert.equal(readyA.workspace.available, true);
  assert.equal(readyA.workspace.tools.terminal, true);
  assert.equal(readyA.workspace.tools.files, true);
  assert.equal(readyA.workspace.tools.jupyter, false);
  await pageA.reload({ waitUntil: "domcontentloaded" });
  await pageA.locator(".workspace-card").waitFor();
  await pageA.locator(".workspace-card").screenshot({
    path: path.join(screenshotDir, "public-workspace-actions.png")
  });

  if (process.env.CORESOME_UI_AUDIT === "1") {
    await inspectLayout(pageA, "instance");
    await pageA.getByRole("tab", { name: "Monitoring" }).click();
    await pageA.locator(".monitoring-panel").waitFor();
    await inspectLayout(pageA, "monitoring");
    await pageA.getByRole("tab", { name: "Overview" }).click();
  }
  const { popup: filePage } = await clickWorkspaceAction(
    pageA,
    /File Manager/
  );
  await waitGatewayNavigation(filePage, `/w/${deploymentA}/files`);
  await filePage.getByRole("heading", { name: "File Manager" }).waitFor();
  await filePage.locator(".storage-meter").waitFor();

  const gpuScriptContents = [
    "import subprocess",
    "import torch",
    "print(subprocess.check_output(['nvidia-smi', '-L'], text=True).strip())",
    "assert torch.cuda.is_available()",
    "assert torch.cuda.device_count() == 2",
    "a = torch.randn((2048, 2048), device='cuda', dtype=torch.float16)",
    "b = torch.randn((2048, 2048), device='cuda', dtype=torch.float16)",
    "c = a @ b",
    "torch.cuda.synchronize()",
    "print('GPU_WORKLOAD_OK', torch.__version__, torch.cuda.device_count(), float(c[0, 0]))"
  ].join("\n");
  const gpuScriptPath = writeWorkFile("browser_gpu.py", gpuScriptContents);
  await filePage.locator('input[type="file"]').setInputFiles(gpuScriptPath);
  const gpuScriptRow = filePage.locator(".transfer-row", {
    hasText: "browser_gpu.py"
  });
  await gpuScriptRow.waitFor({ timeout: 30_000 });
  await gpuScriptRow.getByText("Upload complete").waitFor({
    timeout: 60_000
  });

  await inspectLayout(filePage, "files");
  const { popup: terminalPage } = await clickWorkspaceAction(
    pageA,
    /Open Terminal/
  );
  await waitGatewayNavigation(terminalPage, `/w/${deploymentA}/terminal`);
  await terminalPage
    .locator(".connection-state.connected")
    .waitFor({ timeout: 30_000 });

  await inspectLayout(terminalPage, "terminal");
  await terminalPage.getByRole("button", { name: "New terminal" }).click();
  assert.equal(await terminalPage.locator(".terminal-tab").count(), 2);
  await terminalPage
    .locator(".terminal-pane.active .connection-state.connected")
    .waitFor({ timeout: 30_000 });
  await terminalCommand(
    terminalPage,
    "printf 'TAB2_OK\\n' > /workspace/tab2.txt"
  );
  await waitForFile(filePage, deploymentA, "/tab2.txt");
  await terminalPage
    .locator(".terminal-tab button")
    .filter({ hasText: "Terminal 1" })
    .click();
  await terminalPage
    .locator(".terminal-pane.active .connection-state.connected")
    .waitFor({ timeout: 10_000 });

  await terminalCommand(terminalPage, "sleep 30");
  await terminalPage.waitForTimeout(500);
  await terminalPage.keyboard.press("Control+C");
  await terminalPage.waitForTimeout(400);
  await terminalCommand(
    terminalPage,
    "printf 'CTRL_C_OK\\n' > /workspace/ctrl-c.txt"
  );
  await waitForFile(filePage, deploymentA, "/ctrl-c.txt");

  await terminalPage.getByRole("button", { name: "Fullscreen" }).click();
  await terminalPage
    .getByRole("button", { name: "Exit fullscreen" })
    .waitFor({ timeout: 10_000 });
  assert.equal(
    await terminalPage.evaluate(() => Boolean(document.fullscreenElement)),
    true
  );
  await terminalPage.getByRole("button", { name: "Exit fullscreen" }).click();

  await terminalPage.setViewportSize({ width: 900, height: 700 });
  await terminalPage.waitForTimeout(700);
  await terminalCommand(terminalPage, "stty size > /workspace/size-small.txt");
  await waitForFile(filePage, deploymentA, "/size-small.txt");
  await waitForFileText(
    filePage,
    deploymentA,
    "/size-small.txt",
    (text) => /^\d+ \d+\s*$/.test(text)
  );
  await terminalPage.setViewportSize({ width: 1440, height: 1000 });
  await terminalPage.waitForTimeout(700);
  await terminalCommand(terminalPage, "stty size > /workspace/size-large.txt");
  await waitForFile(filePage, deploymentA, "/size-large.txt");
  await waitForFileText(
    filePage,
    deploymentA,
    "/size-large.txt",
    (text) => /^\d+ \d+\s*$/.test(text)
  );
  await filePage.reload({ waitUntil: "networkidle" });
  const smallSize = fs.readFileSync(
    await downloadThroughUi(filePage, "size-small.txt"),
    "utf8"
  );
  const largeSize = fs.readFileSync(
    await downloadThroughUi(filePage, "size-large.txt"),
    "utf8"
  );
  assert.notEqual(smallSize, largeSize);
  summary.tests.terminal_tabs_ctrl_c_fullscreen_resize = true;

  await terminalCommand(
    terminalPage,
    "cd /workspace && python browser_gpu.py > gpu_output.txt 2>&1; printf 'EXIT:%s\\n' \"$?\" >> gpu_output.txt"
  );
  await waitForFile(filePage, deploymentA, "/gpu_output.txt", 90_000);
  await waitForFileText(
    filePage,
    deploymentA,
    "/gpu_output.txt",
    (text) => text.includes("EXIT:0")
  );
  await filePage.reload({ waitUntil: "networkidle" });
  const gpuOutputPath = await downloadThroughUi(filePage, "gpu_output.txt");
  const gpuOutput = fs.readFileSync(gpuOutputPath, "utf8");
  assert.match(gpuOutput, /GPU_WORKLOAD_OK/);
  assert.match(gpuOutput, /GPU_WORKLOAD_OK 2\.10\.0\+cu128 2/);
  assert.match(gpuOutput, /EXIT:0/);
  summary.tests.pytorch_2x5080_cuda = {
    output_sha256: sha256File(gpuOutputPath),
    gpu_workload_ok: true
  };

  const smallDownload = await downloadThroughUi(filePage, "browser_gpu.py");
  assert.equal(sha256File(smallDownload), sha256File(gpuScriptPath));
  summary.tests.file_manager_small_round_trip = true;

  const largeContents = Buffer.alloc(24 * 1024 * 1024, 0x5a);
  const largePath = writeWorkFile("public-resume.bin", largeContents);
  let uploadPuts = 0;
  let abortedOnce = false;
  const uploadStarted = performance.now();
  await filePage.route("**/files/api/uploads/*", async (route) => {
    if (route.request().method() === "PUT") {
      uploadPuts += 1;
      if (!abortedOnce && uploadPuts === 2) {
        abortedOnce = true;
        await route.abort("failed");
        return;
      }
    }
    await route.continue();
  });
  await filePage.locator('input[type="file"]').setInputFiles(largePath);
  const largeRow = filePage.locator(".transfer-row", {
    hasText: "public-resume.bin"
  });
  await largeRow.waitFor();
  await largeRow.getByText("Upload complete").waitFor({ timeout: 180_000 });
  await filePage.unroute("**/files/api/uploads/*");
  const uploadDuration = performance.now() - uploadStarted;
  assert.equal(abortedOnce, true);
  await filePage.reload({ waitUntil: "networkidle" });
  await filePage.getByText("public-resume.bin").first().waitFor();
  const largeDownload = await downloadThroughUi(
    filePage,
    "public-resume.bin",
    { timed: true }
  );
  assert.equal(
    sha256File(largeDownload.path),
    crypto.createHash("sha256").update(largeContents).digest("hex")
  );
  const mib = largeContents.length / (1024 * 1024);
  summary.tests.public_resumable_transfer = {
    bytes: largeContents.length,
    upload_ms: Math.round(uploadDuration),
    upload_mib_s: Number((mib / (uploadDuration / 1000)).toFixed(2)),
    download_ms: Math.round(largeDownload.duration_ms),
    download_mib_s: Number(
      (mib / (largeDownload.duration_ms / 1000)).toFixed(2)
    )
  };

  const crossAccount = await sessionFetch(
    pageB,
    `/api/v1/instances/${deploymentA}`
  );
  assert.equal(crossAccount.status, 404);
  const forgedGrant = await sessionFetch(
    pageB,
    `/api/v1/instances/${deploymentA}/workspace/grants`,
    { method: "POST", body: { tool: "terminal" } }
  );
  assert.equal(forgedGrant.status, 404);
  summary.tests.cross_account_denied = true;

  const codeGrant = await sessionFetch(
    pageA,
    `/api/v1/instances/${deploymentA}/workspace/grants`,
    { method: "POST", body: { tool: "terminal" } }
  );
  assert.equal(codeGrant.status, 201);
  const connectUrl = new URL(codeGrant.payload.connect_url);
  const code = connectUrl.hash.slice(1);
  const invalidOrigin = await fetch(`${connectUrl.origin}/session/consume`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      Origin: "https://invalid.example"
    },
    body: JSON.stringify({ code })
  });
  assert.equal(invalidOrigin.status, 403);
  const validConsume = await fetch(`${connectUrl.origin}/session/consume`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      Origin: connectUrl.origin
    },
    body: JSON.stringify({ code })
  });
  assert.equal(validConsume.status, 201);
  const replayed = await fetch(`${connectUrl.origin}/session/consume`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      Origin: connectUrl.origin
    },
    body: JSON.stringify({ code })
  });
  assert.equal(replayed.status, 403);
  summary.tests.single_use_origin_bound_grant = true;

  await pageA.getByRole("button", { name: /Stop/ }).click();
  await waitStatus(pageA, deploymentA, ["STOPPED"]);
  await terminalPage
    .locator(".terminal-pane.active .connection-state.disconnected")
    .waitFor({ timeout: 15_000 });
  await pageA.getByRole("button", { name: /Start/ }).click();
  await waitStatus(pageA, deploymentA, ["READY"]);
  const { popup: fileAfterStart } = await clickWorkspaceAction(
    pageA,
    /File Manager/
  );
  await waitGatewayNavigation(fileAfterStart, `/w/${deploymentA}/files`);
  await fileAfterStart.getByText("gpu_output.txt").first().waitFor();
  await fileAfterStart.close();
  await restartAndWait(pageA, deploymentA);
  const { popup: fileAfterRestart } = await clickWorkspaceAction(
    pageA,
    /File Manager/
  );
  await waitGatewayNavigation(fileAfterRestart, `/w/${deploymentA}/files`);
  await fileAfterRestart.getByText("public-resume.bin").first().waitFor();
  await fileAfterRestart.close();
  summary.tests.stop_start_restart_preserve_workspace = true;

  const { popup: logoutTerminal } = await clickWorkspaceAction(
    pageA,
    /Open Terminal/
  );
  await waitGatewayNavigation(logoutTerminal, `/w/${deploymentA}/terminal`);
  await logoutTerminal
    .locator(".connection-state.connected")
    .waitFor({ timeout: 30_000 });
  assert.equal(
    (
      await sessionFetch(pageA, "/api/v1/auth/logout", {
        method: "POST",
        body: {}
      })
    ).status,
    200
  );
  await logoutTerminal
    .locator(".connection-state.disconnected")
    .waitFor({ timeout: 15_000 });
  await login(pageA, accountA);
  await pageA.goto(
    `${BASE_URL}/dashboard/instances/${encodeURIComponent(deploymentA)}`,
    { waitUntil: "domcontentloaded" }
  );
  summary.tests.logout_revokes_public_websocket = true;

  await pageA.getByRole("button", { name: "Terminate" }).click();
  await pageA.locator(".confirm-check input").check();
  await pageA
    .locator("#terminate-name")
    .fill(await pageA.locator(".instance-title-row h1").innerText());
  await pageA.getByRole("button", { name: "Terminate permanently" }).click();
  await waitStatus(pageA, deploymentA, ["TERMINATED"]);
  deploymentA = null;

  deploymentB = await deployFromBrowser(
    pageA,
    offer,
    "JupyterLab",
    `phase2c1-public-jupyter-${Date.now()}`,
    2
  );
  summary.deployment_jupyter = deploymentB;
  const readyB = await waitStatus(pageA, deploymentB, ["READY"]);
  assert.equal(readyB.workspace.tools.jupyter, true);
  await pageA.goto(
    `${BASE_URL}/dashboard/instances/${encodeURIComponent(deploymentB)}`,
    { waitUntil: "domcontentloaded" }
  );
  await pageA.locator(".workspace-card").waitFor();
  await inspectLayout(pageA, "jupyter-access");
  const { popup: jupyterPage } = await clickWorkspaceAction(
    pageA,
    /Open JupyterLab/
  );
  await waitGatewayNavigation(jupyterPage, "/workspace/");
  assert.equal(new URL(jupyterPage.url()).origin, JUPYTER_ORIGIN);
  assert.equal(jupyterPage.url().includes("token="), false);
  await jupyterPage.locator(".jp-LabShell").waitFor({ timeout: 60_000 });
  await jupyterPage.locator("#jupyterlab-splash").waitFor({ state: "hidden", timeout: 60_000 });
  await jupyterPage.screenshot({
    path: path.join(screenshotDir, "public-jupyterlab.png")
  });

  const jupyterCookies = await contextA.cookies(JUPYTER_ORIGIN);
  assert.equal(
    jupyterCookies.some((cookie) =>
      ["coresome_session", "coresome_csrf"].includes(cookie.name)
    ),
    false
  );
  assert.equal(
    await jupyterPage.evaluate(() =>
      document.cookie.includes("coresome_session")
    ),
    false
  );
  const crossOriginSession = await jupyterPage.evaluate(async () => {
    try {
      const response = await fetch(
        "https://31.97.46.227:8443/api/v1/auth/session",
        { credentials: "include" }
      );
      return { readable: true, status: response.status };
    } catch (error) {
      return {
        readable: false,
        error: error instanceof Error ? error.name : "Error"
      };
    }
  });
  assert.equal(crossOriginSession.readable, false);
  summary.tests.jupyter_origin_and_cookie_isolation = true;

  const jupyterResults = await jupyterPage.evaluate(async () => {
    const base = window.location.pathname.match(
      /^\/workspace\/[0-9a-f]{32}\//
    )?.[0];
    if (!base) throw new Error("Jupyter base URL was not found");
    const xsrf =
      document.cookie
        .split(";")
        .map((part) => part.trim())
        .find((part) => part.startsWith("_xsrf="))
        ?.split("=")
        .slice(1)
        .join("=") ?? "";
    const request = async (relative, options = {}) => {
      const response = await fetch(base + relative, {
        credentials: "same-origin",
        ...options,
        headers: {
          ...(options.body ? { "Content-Type": "application/json" } : {}),
          ...(xsrf ? { "X-XSRFToken": decodeURIComponent(xsrf) } : {}),
          ...(options.headers ?? {})
        }
      });
      const payload = await response.json().catch(() => ({}));
      if (!response.ok) {
        throw new Error(`${relative}: HTTP ${response.status}`);
      }
      return payload;
    };
    const kernel = await request("api/kernels", {
      method: "POST",
      body: JSON.stringify({ name: "python3" })
    });
    const sessionId = crypto.randomUUID();
    const messageId = crypto.randomUUID();
    const wsScheme = window.location.protocol === "https:" ? "wss:" : "ws:";
    const kernelOutput = await new Promise((resolve, reject) => {
      const socket = new WebSocket(
        `${wsScheme}//${window.location.host}${base}api/kernels/${kernel.id}/channels?session_id=${sessionId}`
      );
      let output = "";
      const timeout = setTimeout(() => {
        socket.close();
        reject(new Error("kernel timeout"));
      }, 45_000);
      socket.onopen = () =>
        socket.send(
          JSON.stringify({
            header: {
              msg_id: messageId,
              username: "phase2c1",
              session: sessionId,
              msg_type: "execute_request",
              version: "5.3",
              date: new Date().toISOString()
            },
            parent_header: {},
            metadata: {},
            content: {
              code: "import torch; assert torch.cuda.is_available(); assert torch.cuda.device_count() == 2; print('PUBLIC_JUPYTER_CUDA', torch.__version__, torch.cuda.device_count())",
              silent: false,
              store_history: false,
              user_expressions: {},
              allow_stdin: false,
              stop_on_error: true
            },
            buffers: [],
            channel: "shell"
          })
        );
      socket.onmessage = (event) => {
        const message = JSON.parse(event.data);
        if (message.parent_header?.msg_id !== messageId) return;
        if (message.header?.msg_type === "stream") {
          output += message.content.text;
        }
        if (
          message.header?.msg_type === "execute_reply" &&
          message.content.status === "ok"
        ) {
          clearTimeout(timeout);
          socket.close();
          resolve(output);
        }
      };
      socket.onerror = () => reject(new Error("kernel websocket failed"));
      socket.onclose = () => {
        if (!output.includes("PUBLIC_JUPYTER_CUDA")) {
          reject(new Error("kernel closed before output"));
        }
      };
    });

    const terminal = await request("api/terminals", {
      method: "POST",
      body: JSON.stringify({})
    });
    for (let poll = 0; poll < 30; poll += 1) {
      const listed = await request("api/terminals");
      if (listed.some((item) => item.name === terminal.name)) break;
      await new Promise((resolve) => setTimeout(resolve, 100));
    }
    const terminalOutput = await new Promise((resolve, reject) => {
      const socket = new WebSocket(
        `${wsScheme}//${window.location.host}${base}terminals/websocket/${terminal.name}`
      );
      let output = "";
      const timeout = setTimeout(() => {
        socket.close();
        reject(new Error("terminal timeout"));
      }, 15_000);
      socket.onopen = () =>
        socket.send(
          JSON.stringify(["stdin", "printf PUBLIC_JUPYTER_TERMINAL_OK\\r"])
        );
      socket.onmessage = (event) => {
        output += String(event.data);
        if (output.includes("PUBLIC_JUPYTER_TERMINAL_OK")) {
          clearTimeout(timeout);
          socket.close();
          resolve(output);
        }
      };
      socket.onerror = () => reject(new Error("terminal websocket failed"));
    });
    await request("api/contents/notebooks/public-phase2c1.ipynb", {
      method: "PUT",
      body: JSON.stringify({
        type: "notebook",
        format: "json",
        content: {
          cells: [
            {
              cell_type: "code",
              execution_count: null,
              metadata: {},
              outputs: [],
              source: ["print('PUBLIC_PERSISTENCE_OK')"]
            }
          ],
          metadata: {},
          nbformat: 4,
          nbformat_minor: 5
        }
      })
    });
    return { base, kernelOutput, terminalOutput };
  });
  assert.match(jupyterResults.kernelOutput, /PUBLIC_JUPYTER_CUDA 2\.10\.0\+cu128 2/);
  assert.match(jupyterResults.terminalOutput, /PUBLIC_JUPYTER_TERMINAL_OK/);
  const unauthStatus = await fetch(
    `${JUPYTER_ORIGIN}${jupyterResults.base}api/status`,
    { redirect: "manual" }
  );
  assert.ok([401, 403].includes(unauthStatus.status));
  summary.tests.jupyter_kernel_terminal_and_unauth_denial = true;

  await jupyterPage.close();
  await restartAndWait(pageA, deploymentB);
  const { popup: jupyterAfterRestart } = await clickWorkspaceAction(
    pageA,
    /Open JupyterLab/
  );
  await waitGatewayNavigation(jupyterAfterRestart, "/workspace/");
  const persisted = await jupyterAfterRestart.evaluate(async () => {
    const base = window.location.pathname.match(
      /^\/workspace\/[0-9a-f]{32}\//
    )?.[0];
    const response = await fetch(
      base + "api/contents/notebooks/public-phase2c1.ipynb",
      { credentials: "same-origin" }
    );
    return response.status;
  });
  assert.equal(persisted, 200);
  await jupyterAfterRestart.close();
  summary.tests.jupyter_restart_persistence = true;

  await pageA.getByRole("button", { name: "Terminate" }).click();
  await pageA.locator(".confirm-check input").check();
  await pageA
    .locator("#terminate-name")
    .fill(await pageA.locator(".instance-title-row h1").innerText());
  await pageA.getByRole("button", { name: "Terminate permanently" }).click();
  await waitStatus(pageA, deploymentB, ["TERMINATED"]);
  deploymentB = null;
  summary.tests.all_deployments_terminated = true;
  summary.finished_at = new Date().toISOString();
  fs.writeFileSync(
    path.join(workDir, "phase2c1-public-summary.json"),
    JSON.stringify(summary, null, 2) + "\n",
    { mode: 0o600 }
  );
  console.log(JSON.stringify(summary, null, 2));
} finally {
  for (const [page, deploymentId] of [
    [pageA, deploymentA],
    [pageA, deploymentB]
  ]) {
    if (!deploymentId) continue;
    await sessionFetch(
      page,
      `/api/v1/instances/${encodeURIComponent(deploymentId)}/terminate`,
      {
        method: "POST",
        body: { acknowledge_data_loss: true }
      }
    ).catch(() => undefined);
  }
  await browser.close();
}
