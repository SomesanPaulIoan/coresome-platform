import assert from "node:assert/strict";
import crypto from "node:crypto";
import fs from "node:fs";
import path from "node:path";
import { chromium } from "@playwright/test";

const BASE_URL = process.env.CORESOME_E2E_URL ?? "http://100.119.169.43:8443";
const accountAFile = process.env.CORESOME_E2E_ACCOUNT_A;
const accountBFile = process.env.CORESOME_E2E_ACCOUNT_B;
const workDir = process.env.CORESOME_E2E_WORKDIR;
const screenshotDir =
  process.env.CORESOME_E2E_SCREENSHOT_DIR ?? "screenshots/phase2c-live";
const mode = process.env.CORESOME_E2E_MODE ?? "full";
const skipB = process.env.CORESOME_E2E_SKIP_B === "1";
const skipQuota = process.env.CORESOME_E2E_SKIP_QUOTA === "1";
if (!accountAFile || !accountBFile || !workDir) {
  throw new Error(
    "Set CORESOME_E2E_ACCOUNT_A, CORESOME_E2E_ACCOUNT_B and CORESOME_E2E_WORKDIR"
  );
}
const accountA = JSON.parse(fs.readFileSync(accountAFile, "utf8"));
const accountB = JSON.parse(fs.readFileSync(accountBFile, "utf8"));
fs.mkdirSync(workDir, { recursive: true, mode: 0o700 });
fs.mkdirSync(screenshotDir, { recursive: true, mode: 0o700 });

const summary = {
  base_url: BASE_URL,
  mode,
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
          ?.split("=")[1] ?? "";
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
          options.body &&
          typeof options.body !== "string" &&
          !(options.body instanceof Uint8Array)
            ? JSON.stringify(options.body)
            : options.body
      });
      const payload = await response.json().catch(() => ({}));
      return { status: response.status, payload };
    },
    { pathname, options }
  );
}

async function login(page, account) {
  await page.goto(`${BASE_URL}/login`, { waitUntil: "networkidle" });
  await page.locator('input[type="email"]').fill(account.email);
  await page.locator('input[type="password"]').fill(account.password);
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await page.waitForURL("**/dashboard**");
}

async function waitStatus(page, deploymentId, accepted, timeoutMs = 240_000) {
  const deadline = Date.now() + timeoutMs;
  let last = null;
  let lastError = null;
  while (Date.now() < deadline) {
    try {
      const result = await sessionFetch(
        page,
        `/api/v1/instances/${encodeURIComponent(deploymentId)}`
      );
      if (result.status === 200) {
        last = result.payload;
        if (accepted.includes(last.status)) return last;
      } else {
        lastError = `${result.status} ${JSON.stringify(result.payload)}`;
      }
    } catch (error) {
      lastError = error instanceof Error ? error.message : String(error);
    }
    await page.waitForTimeout(1000);
  }
  throw new Error(
    `Timed out waiting for ${accepted.join("/")}; last=${last?.status} reason=${last?.status_reason} error=${lastError}`
  );
}

async function restartAndWait(page, deploymentId) {
  await page.getByRole("button", { name: /Restart/ }).click();
  const transitionDeadline = Date.now() + 60_000;
  let sawTransition = false;
  while (Date.now() < transitionDeadline) {
    try {
      const result = await sessionFetch(
        page,
        `/api/v1/instances/${encodeURIComponent(deploymentId)}`
      );
      if (result.status === 200 && result.payload.status !== "READY") {
        sawTransition = true;
        break;
      }
    } catch {
      // Retry across transient Tailscale transport interruptions.
    }
    await page.waitForTimeout(750);
  }
  assert.equal(sawTransition, true, "restart did not enter a transition state");
  return waitStatus(page, deploymentId, ["READY"], 240_000);
}

async function deployFromBrowser(
  page,
  offer,
  templateName,
  deploymentName
) {
  await page.goto(
    `${BASE_URL}/deploy?offer=${encodeURIComponent(offer.id)}`,
    { waitUntil: "networkidle" }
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
  const browserOnly = await page.locator("#instance-key").inputValue();
  assert.equal(browserOnly, "browser-only");
  await page
    .getByRole("button", { name: "Deploy through scheduler" })
    .click();
  await page.waitForURL(/\/dashboard\/instances\/dep-/, {
    timeout: 30_000
  });
  return decodeURIComponent(page.url().split("/").at(-1));
}

async function terminateExistingTestInstances(page) {
  const listed = await sessionFetch(page, "/api/v1/instances");
  assert.equal(listed.status, 200);
  for (const item of listed.payload.instances ?? []) {
    if (["TERMINATED", "FAILED"].includes(item.status)) continue;
    if (!item.name.startsWith("phase2c-")) continue;
    const terminated = await sessionFetch(
      page,
      `/api/v1/instances/${encodeURIComponent(item.id)}/terminate`,
      {
        method: "POST",
        body: { acknowledge_data_loss: true }
      }
    );
    assert.equal(terminated.status, 202);
    await waitStatus(page, item.id, ["TERMINATED"], 240_000);
  }
}

async function clickWorkspaceAction(page, name) {
  const grantResponse = page.waitForResponse(
    (response) =>
      response.request().method() === "POST" &&
      response.url().endsWith("/workspace/grants")
  );
  const popupPromise = page.waitForEvent("popup");
  await page.getByRole("button", { name }).click();
  const [popup, response] = await Promise.all([
    popupPromise,
    grantResponse
  ]);
  let popupErrors = 0;
  popup.on("console", (message) => {
    if (message.type() === "error") {
      popupErrors += 1;
      if (popupErrors <= 12) {
        console.error("POPUP_CONSOLE", message.text());
      }
    }
  });
  popup.on("pageerror", (error) => {
    console.error("POPUP_PAGE_ERROR", error.message);
  });
  assert.equal(response.status(), 201);
  const grant = await response.json();
  assert.equal(grant.single_use, true);
  assert.match(grant.connect_url, /^https:\/\/.+\/connect#[A-Za-z0-9_-]+$/);
  return { popup, grant };
}

async function waitGatewayNavigation(popup, prefix) {
  try {
    await popup.waitForURL(
      (url) => url.pathname.startsWith(prefix),
      { timeout: 30_000, waitUntil: "domcontentloaded" }
    );
  } catch (error) {
    console.error(
      "GATEWAY_NAVIGATION_ERROR",
      popup.url(),
      (await popup.locator("body").innerText().catch(() => "")).slice(0, 800)
    );
    throw error;
  }
  await popup.waitForLoadState("domcontentloaded");
}

async function terminalCommand(popup, command) {
  const input = popup.locator(".xterm-helper-textarea");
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
      const csrf =
        csrfCookie?.split("=").slice(1).join("=") ?? "";
      const response = await fetch(pathname, {
        ...options,
        credentials: "same-origin",
        headers: {
          ...(options.body &&
          !(options.body instanceof Uint8Array) &&
          typeof options.body !== "string"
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
      return result;
    }
    await filePage.waitForTimeout(500);
  }
  throw new Error(`Timed out waiting for ${filePath}`);
}

async function waitForDownloadedText(
  filePage,
  deploymentId,
  filePath,
  predicate,
  timeoutMs = 45_000
) {
  const deadline = Date.now() + timeoutMs;
  while (Date.now() < deadline) {
    const result = await gatewayFetch(
      filePage,
      `/w/${deploymentId}/files/api/download?path=${encodeURIComponent(filePath)}`
    );
    if (
      result.status === 200 &&
      typeof result.payload === "string" &&
      predicate(result.payload)
    ) {
      return result.payload;
    }
    await filePage.waitForTimeout(500);
  }
  throw new Error(`Timed out waiting for content in ${filePath}`);
}

async function navigateFileManager(filePage, targetPath) {
  const result = await gatewayFetch(
    filePage,
    `/w/${decodeURIComponent(filePage.url().split("/w/")[1].split("/")[0])}/files/api/list?path=${encodeURIComponent(targetPath)}`
  );
  assert.equal(result.status, 200);
  const breadcrumb = filePage.locator(".breadcrumbs button").last();
  if (targetPath === "/") {
    await filePage.locator(".breadcrumbs button").first().click();
  } else {
    await filePage.reload({ waitUntil: "networkidle" });
    await filePage.locator(".breadcrumbs button").first().waitFor();
  }
}

async function downloadThroughUi(filePage, filename) {
  await filePage
    .getByRole("button", { name: `Download ${filename}` })
    .waitFor();
  const downloadPromise = filePage.waitForEvent("download");
  await filePage
    .getByRole("button", { name: `Download ${filename}` })
    .click();
  const download = await downloadPromise;
  const output = path.join(workDir, `${crypto.randomUUID()}-${filename}`);
  await download.saveAs(output);
  return output;
}

const browser = await chromium.launch({
  executablePath: process.env.CORESOME_CHROME ?? "/usr/bin/google-chrome",
  headless: true,
  args: ["--no-sandbox"]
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
      // The fallback download path remains available.
    }
  });
}
const pageA = await contextA.newPage();
const pageB = await contextB.newPage();
let deploymentA = null;
let deploymentB = null;

try {
  const offers = (await (
    await fetch(`${BASE_URL}/api/v1/public/offers`)
  ).json()).offers;
  const offer = offers.find(
    (item) =>
      item.model === "NVIDIA GeForce RTX 4090" &&
      item.location === "EU West · Site B" &&
      item.deployable &&
      item.supported_gpu_counts.includes(1)
  );
  assert.ok(offer, "Rig 2 RTX 4090 offer is required");

  await login(pageA, accountA);
  await login(pageB, accountB);
  await terminateExistingTestInstances(pageA);
  await terminateExistingTestInstances(pageB);
  await pageA.goto(`${BASE_URL}/dashboard/ssh-keys`, {
    waitUntil: "networkidle"
  });
  assert.equal(
    (await sessionFetch(pageA, "/api/v1/account/ssh-keys")).payload.ssh_keys
      .length,
    0,
    "Account A must have no personal SSH key"
  );

  deploymentA = await deployFromBrowser(
    pageA,
    offer,
    "PyTorch + CUDA",
    `phase2c-browser-${Date.now()}`
  );
  summary.deployment_a = deploymentA;
  const readyA = await waitStatus(pageA, deploymentA, ["READY"]);
  assert.equal(readyA.ssh, null);
  assert.equal(readyA.workspace.available, true);
  assert.equal(readyA.workspace.personal_ssh_available, false);
  assert.equal(readyA.workspace.tools.terminal, true);
  assert.equal(readyA.workspace.tools.files, true);
  await pageA
    .locator(".workspace-card")
    .screenshot({ path: path.join(screenshotDir, "workspace-actions.png") });

  if (!skipB) {
    deploymentB = await deployFromBrowser(
      pageB,
      offer,
      "JupyterLab",
      `phase2c-jupyter-${Date.now()}`
    );
    summary.deployment_b = deploymentB;
    const readyB = await waitStatus(pageB, deploymentB, ["READY"]);
    assert.equal(readyB.ssh, null);
    assert.equal(readyB.workspace.tools.jupyter, true);

    const crossAccount = await sessionFetch(
      pageB,
      `/api/v1/instances/${deploymentA}`
    );
    assert.equal(crossAccount.status, 404);
    summary.tests.cross_account_hidden = true;
  }

  const { popup: filePage } = await clickWorkspaceAction(
    pageA,
    /File Manager/
  );
  await waitGatewayNavigation(filePage, `/w/${deploymentA}/files`);
  await filePage.getByRole("heading", { name: "File Manager" }).waitFor();
  filePage.on("response", async (response) => {
    if (
      response.url().includes("/files/api/") &&
      response.status() >= 400
    ) {
      const body = await response.text().catch(() => "");
      console.error("FILE_API_ERROR", response.status(), body);
    }
  });
  try {
    await filePage.locator(".storage-meter").waitFor();
  } catch (error) {
    await filePage.screenshot({
      path: path.join(screenshotDir, "file-manager-error.png")
    });
    console.error(
      "FILE_MANAGER_BODY",
      (await filePage.locator("body").innerText()).slice(0, 1200)
    );
    throw error;
  }
  await filePage.screenshot({
    path: path.join(screenshotDir, "file-manager-empty.png")
  });

  const gpuScript = writeWorkFile(
    "browser_gpu.py",
    [
      "import subprocess",
      "import torch",
      "print(subprocess.check_output(['nvidia-smi', '-L'], text=True).strip())",
      "print('torch', torch.__version__, 'cuda', torch.version.cuda)",
      "assert torch.cuda.is_available()",
      "print('gpu_count', torch.cuda.device_count())",
      "a = torch.randn((2048, 2048), device='cuda', dtype=torch.float16)",
      "b = torch.randn((2048, 2048), device='cuda', dtype=torch.float16)",
      "c = a @ b",
      "torch.cuda.synchronize()",
      "print('GPU_WORKLOAD_OK', float(c[0, 0]))"
    ].join("\n")
  );
  await filePage.locator('input[type="file"]').setInputFiles(gpuScript);
  await filePage.getByText("browser_gpu.py").first().waitFor({
    timeout: 30_000
  });

  const { popup: terminalPage } = await clickWorkspaceAction(
    pageA,
    /Open Terminal/
  );
  terminalPage.on("console", (message) => {
    if (message.type() === "error") {
      console.error("TERMINAL_CONSOLE", message.text());
    }
  });
  terminalPage.on("websocket", (websocket) => {
    websocket.on("socketerror", (error) =>
      console.error("TERMINAL_WS_ERROR", error)
    );
    websocket.on("close", () => {
      // Intentionally close after reconnect/termination in later assertions.
    });
  });
  await waitGatewayNavigation(terminalPage, `/w/${deploymentA}/terminal`);
  try {
    await terminalPage
      .locator(".connection-state.connected")
      .waitFor({ timeout: 30_000 });
  } catch (error) {
    await terminalPage.screenshot({
      path: path.join(screenshotDir, "terminal-error.png")
    });
    console.error(
      "TERMINAL_BODY",
      (await terminalPage.locator("body").innerText()).slice(0, 1200)
    );
    throw error;
  }
  await terminalPage.waitForTimeout(1000);
  await terminalCommand(
    terminalPage,
    "cd /workspace && python browser_gpu.py > gpu_output.txt 2>&1; printf 'EXIT:%s\\n' \"$?\" >> gpu_output.txt"
  );
  await waitForFile(filePage, deploymentA, "/gpu_output.txt");
  await waitForDownloadedText(
    filePage,
    deploymentA,
    "/gpu_output.txt",
    (text) => text.includes("GPU_WORKLOAD_OK") && text.includes("EXIT:")
  );
  await filePage.reload({ waitUntil: "networkidle" });
  await filePage.getByText("gpu_output.txt").first().waitFor();
  await filePage.screenshot({
    path: path.join(screenshotDir, "file-manager-uploaded.png")
  });
  const gpuOutputPath = await downloadThroughUi(filePage, "gpu_output.txt");
  const gpuOutput = fs.readFileSync(gpuOutputPath, "utf8");
  assert.match(gpuOutput, /GPU_WORKLOAD_OK/);
  assert.match(gpuOutput, /EXIT:0/);
  assert.match(gpuOutput, /torch 2\.10\.0\+cu128 cuda 12\.8/);
  summary.tests.web_terminal_real_pty_and_gpu = {
    output_sha256: crypto
      .createHash("sha256")
      .update(fs.readFileSync(gpuOutputPath))
      .digest("hex"),
    gpu_workload_ok: true
  };

  const smallChecksum = crypto
    .createHash("sha256")
    .update(fs.readFileSync(gpuScript))
    .digest("hex");
  const downloadedScript = await downloadThroughUi(
    filePage,
    "browser_gpu.py"
  );
  const downloadedChecksum = crypto
    .createHash("sha256")
    .update(fs.readFileSync(downloadedScript))
    .digest("hex");
  assert.equal(downloadedChecksum, smallChecksum);
  summary.tests.small_upload = {
    sha256: smallChecksum,
    checksum_matches: true
  };

  const largeContents = Buffer.alloc(24 * 1024 * 1024, 0x5a);
  const largePath = writeWorkFile("large-resume.bin", largeContents);
  let uploadPuts = 0;
  let abortedOnce = false;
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
  await filePage
    .locator(".transfer-row", { hasText: "large-resume.bin" })
    .getByText(/Upload complete|EXIT|finished/i)
    .waitFor({ timeout: 90_000 })
    .catch(async () => {
      await filePage.getByText("Upload complete").waitFor({
        timeout: 90_000
      });
    });
  await filePage.unroute("**/files/api/uploads/*");
  assert.equal(abortedOnce, true);
  await filePage.reload({ waitUntil: "networkidle" });
  const largeDownload = await downloadThroughUi(
    filePage,
    "large-resume.bin"
  );
  assert.equal(
    crypto.createHash("sha256").update(fs.readFileSync(largeDownload)).digest("hex"),
    crypto.createHash("sha256").update(largeContents).digest("hex")
  );
  summary.tests.resumable_large_upload = {
    bytes: largeContents.length,
    chunks_attempted: uploadPuts,
    recovered_after_injected_interruption: true
  };

  const cancelContents = Buffer.alloc(16 * 1024 * 1024, 0x3c);
  const cancelPath = writeWorkFile("cancel-me.bin", cancelContents);
  await filePage.route("**/files/api/uploads/*", async (route) => {
    if (
      route.request().method() === "PUT" &&
      route.request().url().includes("cancel-me.bin")
    ) {
      await new Promise((resolve) => setTimeout(resolve, 7000));
      await route.abort("failed").catch(() => undefined);
      return;
    }
    await route.continue();
  });
  await filePage.locator('input[type="file"]').setInputFiles(cancelPath);
  const cancelRow = filePage.locator(".transfer-row", {
    hasText: "cancel-me.bin"
  });
  await cancelRow.waitFor();
  await cancelRow
    .getByRole("button", { name: /Cancel upload/ })
    .click();
  await cancelRow.getByText(/Cancelled/i).waitFor({ timeout: 15_000 });
  await filePage.unroute("**/files/api/uploads/*");
  summary.tests.upload_cancellation = true;

  await filePage.getByRole("button", { name: "New folder" }).click();
  await filePage.locator(".modal input").fill("phase2c-dir");
  await filePage.getByRole("button", { name: "Confirm" }).click();
  await filePage.getByText("phase2c-dir").first().waitFor();

  await filePage
    .getByRole("checkbox", { name: "Select gpu_output.txt" })
    .check();
  await filePage.getByRole("button", { name: "Copy" }).click();
  await filePage.locator(".modal input").fill("/phase2c-dir");
  await filePage.getByRole("button", { name: "Confirm" }).click();
  await filePage.getByText("phase2c-dir").first().dblclick();
  await filePage.getByText("gpu_output.txt").first().waitFor();
  await filePage
    .getByRole("checkbox", { name: "Select gpu_output.txt" })
    .check();
  await filePage.getByRole("button", { name: "Rename" }).click();
  await filePage.locator(".modal input").fill("renamed-output.txt");
  await filePage.getByRole("button", { name: "Confirm" }).click();
  await filePage.getByText("renamed-output.txt").first().waitFor();
  await filePage
    .getByRole("checkbox", { name: "Select renamed-output.txt" })
    .check();
  await filePage.getByRole("button", { name: "Delete" }).click();
  await filePage.getByRole("button", { name: "Confirm" }).click();
  await filePage.getByText("renamed-output.txt").waitFor({ state: "detached" });
  summary.tests.file_manager_navigation_copy_rename_delete = true;

  if (!skipQuota) {
    await terminalCommand(
      terminalPage,
      "fallocate -l 21G /workspace/quota-test.bin > /workspace/quota-result.txt 2>&1; code=$?; rm -f /workspace/quota-test.bin; printf 'EXIT:%s\\n' \"$code\" >> /workspace/quota-result.txt"
    );
    await waitForFile(filePage, deploymentA, "/quota-result.txt");
    await waitForDownloadedText(
      filePage,
      deploymentA,
      "/quota-result.txt",
      (text) => text.includes("EXIT:"),
      300_000
    );
    await filePage.reload({ waitUntil: "networkidle" });
    const quotaOutput = fs.readFileSync(
      await downloadThroughUi(filePage, "quota-result.txt"),
      "utf8"
    );
    assert.match(quotaOutput, /EXIT:1/);
    assert.match(quotaOutput, /No space left on device/i);
    summary.tests.quota_enforced = true;
  }

  await terminalPage.screenshot({
    path: path.join(screenshotDir, "web-terminal.png")
  });
  await pageA.getByRole("button", { name: /Stop/ }).click();
  await waitStatus(pageA, deploymentA, ["STOPPED"]);
  await terminalPage
    .locator(".connection-state.disconnected")
    .waitFor({ timeout: 15_000 });
  summary.tests.stop_disconnects_sessions = true;
  await pageA.getByRole("button", { name: /Start/ }).click();
  await waitStatus(pageA, deploymentA, ["READY"]);
  const { popup: fileAfterStart } = await clickWorkspaceAction(
    pageA,
    /File Manager/
  );
  await waitGatewayNavigation(fileAfterStart, `/w/${deploymentA}/files`);
  await fileAfterStart.getByText("gpu_output.txt").first().waitFor();
  summary.tests.stop_start_preserves_workspace = true;
  await fileAfterStart.close();

  await restartAndWait(pageA, deploymentA);
  const { popup: fileAfterRestart } = await clickWorkspaceAction(
    pageA,
    /File Manager/
  );
  await waitGatewayNavigation(fileAfterRestart, `/w/${deploymentA}/files`);
  await fileAfterRestart.getByText("gpu_output.txt").first().waitFor();
  summary.tests.restart_preserves_workspace = true;
  await fileAfterRestart.close();

  const { popup: logoutTerminal } = await clickWorkspaceAction(
    pageA,
    /Open Terminal/
  );
  await waitGatewayNavigation(logoutTerminal, `/w/${deploymentA}/terminal`);
  await logoutTerminal
    .locator(".connection-state.connected")
    .waitFor({ timeout: 30_000 });
  assert.equal(
    (await sessionFetch(pageA, "/api/v1/auth/logout", {
      method: "POST",
      body: {}
    })).status,
    200
  );
  await logoutTerminal
    .locator(".connection-state.disconnected")
    .waitFor({ timeout: 12_000 });
  summary.tests.logout_revokes_workspace = true;
  await login(pageA, accountA);

  const jupyterAction = "Open JupyterLab";
  const { popup: jupyterPage, grant: jupyterGrant } =
    await clickWorkspaceAction(pageB, jupyterAction);
  let jupyterAuthorizationLeak = false;
  jupyterPage.on("request", (request) => {
    if (
      /^(token|bearer)\s+/i.test(request.headers().authorization ?? "")
    ) {
      jupyterAuthorizationLeak = true;
    }
  });
  await waitGatewayNavigation(jupyterPage, "/workspace/");
  assert.ok(!jupyterPage.url().includes("token="));
  assert.equal(jupyterAuthorizationLeak, false);
  await jupyterPage.locator(".jp-LabShell").waitFor({ timeout: 60_000 });
  summary.tests.jupyter_gateway_authenticated_without_token_url = true;
  await jupyterPage.screenshot({
    path: path.join(screenshotDir, "jupyterlab.png")
  });

  const jupyterResults = await jupyterPage.evaluate(async () => {
    const base = window.location.pathname.match(/^\/workspace\/[0-9a-f]{32}\//)?.[0];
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
        throw new Error(
          `${base}${relative} (page ${window.location.pathname}): HTTP ${
            response.status
          } ${JSON.stringify(payload)}`
        );
      }
      return payload;
    };
    const kernel = await request("api/kernels", {
      method: "POST",
      body: JSON.stringify({ name: "python3" })
    });
    const sessionId = crypto.randomUUID();
    const wsScheme = window.location.protocol === "https:" ? "wss:" : "ws:";
    const kernelOutput = await new Promise((resolve, reject) => {
      const socket = new WebSocket(
        `${wsScheme}//${window.location.host}${base}api/kernels/${kernel.id}/channels?session_id=${sessionId}`
      );
      const messageId = crypto.randomUUID();
      let output = "";
      const timeout = setTimeout(() => {
        socket.close();
        reject(new Error("Jupyter kernel WebSocket timed out"));
      }, 45_000);
      socket.onopen = () => {
        socket.send(
          JSON.stringify({
            header: {
              msg_id: messageId,
              username: "phase2c",
              session: sessionId,
              msg_type: "execute_request",
              version: "5.3",
              date: new Date().toISOString()
            },
            parent_header: {},
            metadata: {},
            content: {
              code:
                "import torch; assert torch.cuda.is_available(); print('JUPYTER_CUDA', torch.__version__, torch.cuda.device_count(), torch.cuda.get_device_name(0))",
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
      };
      socket.onmessage = (event) => {
        const message = JSON.parse(event.data);
        if (message.parent_header?.msg_id !== messageId) return;
        const messageType = message.header?.msg_type;
        if (messageType === "stream") output += message.content.text;
        if (
          messageType === "execute_reply" &&
          message.content.status === "ok"
        ) {
          clearTimeout(timeout);
          socket.close();
          resolve(output);
        }
      };
      socket.onerror = () => {
        clearTimeout(timeout);
        reject(new Error("Jupyter kernel WebSocket failed"));
      };
      socket.onclose = (event) => {
        if (!output) {
          clearTimeout(timeout);
          reject(
            new Error(
              `Jupyter kernel WebSocket closed before execution: ${event.code} ${event.reason}`
            )
          );
        }
      };
    });

    const terminal = await request("api/terminals", {
      method: "POST",
      body: JSON.stringify({})
    });
    const terminalCandidates = [
      `${base}terminals/websocket/${terminal.name}`,
      `${base}api/terminals/websocket/${terminal.name}`,
      `${base}api/terminals/${terminal.name}`
    ];
    let terminalOutput = "";
    let terminalUrl = "";
    let lastError = null;
    for (const candidate of terminalCandidates) {
      try {
        terminalOutput = await new Promise((resolve, reject) => {
          const socket = new WebSocket(
            `${wsScheme}//${window.location.host}${candidate}`
          );
          let output = "";
          const timeout = setTimeout(() => {
            socket.close();
            reject(new Error("terminal timeout"));
          }, 15_000);
          socket.onopen = () =>
            socket.send(
              JSON.stringify(["stdin", "printf JUPYTER_TERMINAL_OK\\r"])
            );
          socket.onmessage = (event) => {
            output += String(event.data);
            if (output.includes("JUPYTER_TERMINAL_OK")) {
              clearTimeout(timeout);
              socket.close();
              resolve(output);
            }
          };
          socket.onerror = () => {
            clearTimeout(timeout);
            reject(new Error("terminal websocket error"));
          };
          socket.onclose = () => {
            if (!output.includes("JUPYTER_TERMINAL_OK")) {
              clearTimeout(timeout);
              reject(new Error("terminal closed before output"));
            }
          };
        });
        terminalUrl = candidate;
        break;
      } catch (error) {
        lastError = error;
      }
    }
    if (!terminalUrl) throw lastError ?? new Error("Jupyter terminal failed");

    const notebook = {
      cells: [
        {
          cell_type: "markdown",
          metadata: {},
          source: ["# Phase 2C live validation"]
        },
        {
          cell_type: "code",
          execution_count: null,
          metadata: {},
          outputs: [],
          source: ["print('JUPYTER_PERSISTENCE_OK')"]
        }
      ],
      metadata: {},
      nbformat: 4,
      nbformat_minor: 5
    };
    await request("api/contents/notebooks/phase2c-live.ipynb", {
      method: "PUT",
      body: JSON.stringify({
        type: "notebook",
        format: "json",
        content: notebook
      })
    });
    const examples = await request("api/contents/notebooks/coresome-examples");
    return {
      base,
      kernel_output: kernelOutput,
      terminal_url: terminalUrl,
      terminal_output: terminalOutput,
      notebook_saved: true,
      examples: examples.content.map((entry) => entry.name)
    };
  });
  assert.match(jupyterResults.kernel_output, /JUPYTER_CUDA/);
  assert.match(jupyterResults.kernel_output, /2\.10\.0\+cu128/);
  assert.match(jupyterResults.terminal_output, /JUPYTER_TERMINAL_OK/);
  assert.ok(jupyterResults.examples.length >= 5);
  summary.tests.jupyter_kernel_websocket_cuda = jupyterResults.kernel_output.trim();
  summary.tests.jupyter_terminal_websocket = true;
  summary.tests.jupyter_examples = jupyterResults.examples.sort();

  const unauthenticated = await fetch(jupyterPage.url(), {
    redirect: "manual"
  });
  assert.equal(unauthenticated.status, 401);
  summary.tests.jupyter_unauthenticated_denied = true;

  await jupyterPage.close();
  await restartAndWait(pageB, deploymentB);
  const { popup: jupyterAfterRestart } = await clickWorkspaceAction(
    pageB,
    jupyterAction
  );
  await waitGatewayNavigation(jupyterAfterRestart, "/workspace/");
  const persisted = await jupyterAfterRestart.evaluate(async () => {
    const base = window.location.pathname.match(/^\/workspace\/[0-9a-f]{32}\//)?.[0];
    const response = await fetch(base + "api/contents/notebooks/phase2c-live.ipynb", {
      credentials: "same-origin"
    });
    return { status: response.status, payload: await response.json() };
  });
  assert.equal(persisted.status, 200);
  summary.tests.jupyter_restart_persists_files = true;
  await jupyterAfterRestart.close();

  await pageA.getByRole("button", { name: /Open JupyterLab/ }).count().then(
    (count) => assert.equal(count, 0)
  );
  await pageB.getByRole("button", { name: "Terminate" }).click();
  await pageB.locator(".confirm-check input").check();
  await pageB
    .locator("#terminate-name")
    .fill(await pageB.locator(".instance-title-row h1").innerText());
  await pageB.getByRole("button", { name: "Terminate permanently" }).click();
  await waitStatus(pageB, deploymentB, ["TERMINATED"]);
  deploymentB = null;

  const { popup: terminalAfterConcurrentTerminate } =
    await clickWorkspaceAction(pageA, /Open Terminal/);
  await waitGatewayNavigation(
    terminalAfterConcurrentTerminate,
    `/w/${deploymentA}/terminal`
  );
  await terminalAfterConcurrentTerminate
    .locator(".connection-state.connected")
    .waitFor({ timeout: 30_000 });
  summary.tests.concurrent_instances_independent = true;
  await terminalAfterConcurrentTerminate.close();

  const codeGrant = await sessionFetch(
    pageA,
    `/api/v1/instances/${deploymentA}/workspace/grants`,
    { method: "POST", body: { tool: "terminal" } }
  );
  assert.equal(codeGrant.status, 201);
  const connectUrl = new URL(codeGrant.payload.connect_url);
  const replayCode = connectUrl.hash.slice(1);
  const invalidOrigin = await fetch(`${connectUrl.origin}/session/consume`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      Origin: "https://invalid.example"
    },
    body: JSON.stringify({ code: replayCode })
  });
  assert.equal(invalidOrigin.status, 403);
  const validConsume = await fetch(`${connectUrl.origin}/session/consume`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      Origin: connectUrl.origin
    },
    body: JSON.stringify({ code: replayCode })
  });
  assert.equal(validConsume.status, 201);
  const replay = await fetch(`${connectUrl.origin}/session/consume`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      Origin: connectUrl.origin
    },
    body: JSON.stringify({ code: replayCode })
  });
  assert.equal(replay.status, 403);
  summary.tests.single_use_origin_bound_grant = true;

  await pageA.getByRole("button", { name: "Terminate" }).click();
  await pageA.locator(".confirm-check input").check();
  await pageA
    .locator("#terminate-name")
    .fill(await pageA.locator(".instance-title-row h1").innerText());
  await pageA.getByRole("button", { name: "Terminate permanently" }).click();
  await waitStatus(pageA, deploymentA, ["TERMINATED"]);
  deploymentA = null;
  summary.tests.all_test_instances_terminated = true;
  summary.finished_at = new Date().toISOString();

  const summaryPath = path.join(workDir, "phase2c-live-summary.json");
  fs.writeFileSync(summaryPath, JSON.stringify(summary, null, 2) + "\n", {
    mode: 0o600
  });
  console.log(JSON.stringify(summary, null, 2));
} finally {
  if (deploymentA) {
    await sessionFetch(pageA, `/api/v1/instances/${deploymentA}/terminate`, {
      method: "POST",
      body: { acknowledge_data_loss: true }
    }).catch(() => undefined);
  }
  if (deploymentB) {
    await sessionFetch(pageB, `/api/v1/instances/${deploymentB}/terminate`, {
      method: "POST",
      body: { acknowledge_data_loss: true }
    }).catch(() => undefined);
  }
  await browser.close();
}
