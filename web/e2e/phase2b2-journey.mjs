import assert from "node:assert/strict";
import crypto from "node:crypto";
import fs from "node:fs";
import path from "node:path";
import { execFileSync } from "node:child_process";
import { chromium } from "@playwright/test";

const BASE_URL = process.env.CORESOME_E2E_URL ?? "http://100.119.169.43:8443";
const accountFile = process.env.CORESOME_E2E_ACCOUNT_FILE;
const privateKey = process.env.CORESOME_E2E_PRIVATE_KEY;
const workDir = process.env.CORESOME_E2E_WORKDIR;
if (!accountFile || !privateKey || !workDir) {
  throw new Error(
    "Set CORESOME_E2E_ACCOUNT_FILE, CORESOME_E2E_PRIVATE_KEY and CORESOME_E2E_WORKDIR"
  );
}

const account = JSON.parse(fs.readFileSync(accountFile, "utf8"));
const publicKey = fs.readFileSync(`${privateKey}.pub`, "utf8").trim();
const name = `phase2b2-live-${Date.now()}`;
const summary = { base_url: BASE_URL, name };

async function jsonFetch(url, options = {}) {
  const response = await fetch(url, options);
  const payload = await response.json();
  if (!response.ok) {
    throw new Error(`${response.status} ${payload.error}: ${payload.message}`);
  }
  return payload;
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
        headers: {
          ...(options.body ? { "Content-Type": "application/json" } : {}),
          ...(options.method && options.method !== "GET"
            ? { "X-CSRF-Token": decodeURIComponent(csrf) }
            : {})
        }
      });
      const payload = await response.json();
      return { status: response.status, payload };
    },
    { pathname, options }
  );
}

async function detail(page, deploymentId) {
  const response = await sessionFetch(
    page,
    `/api/v1/instances/${encodeURIComponent(deploymentId)}`
  );
  assert.equal(response.status, 200);
  return response.payload;
}

async function waitStatus(
  page,
  deploymentId,
  accepted,
  timeoutMs = 180_000
) {
  const deadline = Date.now() + timeoutMs;
  let last = null;
  while (Date.now() < deadline) {
    last = await detail(page, deploymentId);
    if (accepted.includes(last.status)) return last;
    await page.waitForTimeout(1000);
  }
  throw new Error(
    `Timed out waiting for ${accepted.join("/")}; last status=${last?.status} reason=${last?.status_reason}`
  );
}

function sshArgs(deployment, extra = []) {
  const ssh = deployment.ssh;
  return [
    "-i",
    privateKey,
    "-p",
    String(ssh.port),
    "-o",
    "IdentitiesOnly=yes",
    "-o",
    "BatchMode=yes",
    "-o",
    "StrictHostKeyChecking=yes",
    "-o",
    `UserKnownHostsFile=${path.join(workDir, "known_hosts")}`,
    "-o",
    "ConnectTimeout=10",
    "-o",
    "ClearAllForwardings=yes",
    ...extra,
    `${ssh.user}@${ssh.host}`
  ];
}

function remote(deployment, command, extra = []) {
  return execFileSync(
    "ssh",
    [...sshArgs(deployment, extra), command],
    {
      encoding: "utf8",
      timeout: 60_000,
      maxBuffer: 4 * 1024 * 1024
    }
  ).trim();
}

function hostKey(deployment) {
  const scan = execFileSync(
    "ssh-keyscan",
    [
      "-T",
      "10",
      "-p",
      String(deployment.ssh.port),
      deployment.ssh.host
    ],
    { encoding: "utf8", timeout: 20_000, maxBuffer: 1024 * 1024 }
  );
  const line = scan
    .split("\n")
    .find((item) => item && !item.startsWith("#") && item.includes("ssh-ed25519"));
  assert.ok(line, "ssh-keyscan did not return an Ed25519 host key");
  const [, algorithm, encoded] = line.trim().split(/\s+/);
  const fingerprint =
    "SHA256:" +
    crypto
      .createHash("sha256")
      .update(Buffer.from(encoded, "base64"))
      .digest("base64")
      .replace(/=+$/, "");
  fs.writeFileSync(
    path.join(workDir, "known_hosts"),
    `[${deployment.ssh.host}]:${deployment.ssh.port} ${algorithm} ${encoded}\n`,
    { mode: 0o600 }
  );
  return fingerprint;
}

const browser = await chromium.launch({
  executablePath: process.env.CORESOME_CHROME ?? "/usr/bin/google-chrome",
  headless: true,
  args: ["--no-sandbox"]
});
const context = await browser.newContext({
  viewport: { width: 1360, height: 960 }
});
const page = await context.newPage();
let deploymentId = null;

try {
  const offers = (await jsonFetch(`${BASE_URL}/api/v1/public/offers`)).offers;
  const siteC = offers.find(
    (offer) =>
      offer.model === "NVIDIA GeForce RTX 5080" &&
      offer.location === "EU West · Site C" &&
      offer.deployable
  );
  const siteD = offers.find(
    (offer) =>
      offer.model === "NVIDIA GeForce RTX 5080" &&
      offer.location === "EU West · Site D" &&
      offer.deployable
  );
  assert.ok(siteC && siteD, "qualified Site C and Site D offers are required");

  await page.goto(`${BASE_URL}/login`, { waitUntil: "networkidle" });
  await page.locator('input[type="email"]').fill(account.email);
  await page.locator('input[type="password"]').fill(account.password);
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await page.waitForURL("**/dashboard**");

  await page.goto(`${BASE_URL}/dashboard/ssh-keys`, {
    waitUntil: "networkidle"
  });
  const existingKeys = await sessionFetch(page, "/api/v1/account/ssh-keys");
  assert.equal(existingKeys.status, 200);
  if (
    !existingKeys.payload.ssh_keys.some(
      (key) => key.public_key === publicKey
    )
  ) {
    await page.locator("#key-name").fill("Phase 2B.2 acceptance");
    await page.locator("#key-value").fill(publicKey);
    await page.getByRole("button", { name: "Save public key" }).click();
    await page.getByText("Phase 2B.2 acceptance").waitFor();
  }

  await page.goto(`${BASE_URL}/deploy?offer=${encodeURIComponent(siteD.id)}`, {
    waitUntil: "networkidle"
  });
  await page.getByRole("button", { name: "Continue" }).click();
  const disabledPytorch = page
    .locator(".template-option[disabled]")
    .filter({ hasText: "PyTorch + CUDA" });
  await disabledPytorch.waitFor();
  const disabledReason = await disabledPytorch.locator("small").innerText();
  assert.match(disabledReason, /exact host, GPU family, and GPU count/);
  summary.site_d_pytorch = {
    disabled: true,
    reason: disabledReason
  };

  await page.goto(`${BASE_URL}/deploy?offer=${encodeURIComponent(siteC.id)}`, {
    waitUntil: "networkidle"
  });
  await page.getByRole("button", { name: "Continue" }).click();
  const pytorch = page
    .locator(".template-option:not([disabled])")
    .filter({ hasText: "PyTorch + CUDA" });
  await pytorch.waitFor();
  await pytorch.click();
  await page.getByRole("button", { name: "Continue" }).click();
  await page.locator(".included-package-grid").waitFor();
  await page
    .locator('[aria-label="Total local encrypted SSD value"]')
    .fill("20");
  await page.getByRole("button", { name: "Continue" }).click();
  await page.locator("#instance-name").fill(name);
  const deployButton = page.getByRole("button", {
    name: "Deploy through scheduler"
  });
  await deployButton.waitFor();
  await page.waitForFunction(
    () =>
      Array.from(document.querySelectorAll("button")).some(
        (button) =>
          button.textContent?.includes("Deploy through scheduler") &&
          !button.disabled
      ),
    null,
    { timeout: 30_000 }
  );
  await deployButton.click();
  await page.waitForURL(/\/dashboard\/instances\/dep-/, { timeout: 30_000 });
  deploymentId = page.url().split("/").at(-1);
  summary.deployment_id = deploymentId;

  let ready = await waitStatus(page, deploymentId, ["READY"]);
  assert.ok(ready.ssh?.host_key_fingerprint?.startsWith("SHA256:"));
  const fingerprint = hostKey(ready);
  assert.equal(fingerprint, ready.ssh.host_key_fingerprint);
  summary.ssh = {
    host: ready.ssh.host,
    port: ready.ssh.port,
    fingerprint,
    fingerprint_matches_dashboard: true
  };

  await page.waitForTimeout(8_000);
  const idleMetrics = await sessionFetch(
    page,
    `/api/v1/instances/${deploymentId}/metrics`
  );
  assert.equal(idleMetrics.status, 200);
  summary.idle_gpu = {
    utilization_status: idleMetrics.payload.gpu[0].utilization_status,
    utilization_percent: idleMetrics.payload.gpu[0].utilization_percent,
    reported_utilization_percent:
      idleMetrics.payload.gpu[0].utilization_reported_percent,
    vram_used_mb: idleMetrics.payload.gpu[0].vram_used_mb,
    power_draw_w: idleMetrics.payload.gpu[0].power_draw_w,
    compute_process_count: idleMetrics.payload.gpu[0].compute_process_count,
    reason: idleMetrics.payload.gpu[0].utilization_reason
  };
  if (
    summary.idle_gpu.reported_utilization_percent >= 95 &&
    summary.idle_gpu.vram_used_mb <= 128 &&
    summary.idle_gpu.power_draw_w <= 80 &&
    summary.idle_gpu.compute_process_count === 0
  ) {
    assert.equal(summary.idle_gpu.utilization_status, "unreliable");
    assert.equal(summary.idle_gpu.utilization_percent, null);
  }

  const marker = `persist-${Date.now()}`;
  const remoteVersion = remote(
    ready,
    "printf '%s\\n' \"$CORESOME_INSTANCE_ID\" > /workspace/persist.txt; " +
      `printf '%s\\n' '${marker}' >> /workspace/persist.txt; ` +
      "python3 -c 'import torch; print(torch.__version__, torch.cuda.is_available(), torch.cuda.device_count())'"
  );
  assert.match(remoteVersion, /^2\.9\.1\b.*True\s+1$/m);

  const localUpload = path.join(workDir, "scp-upload.txt");
  fs.writeFileSync(localUpload, `scp-${marker}\n`);
  const commonSsh = [
    "-i",
    privateKey,
    "-o",
    "IdentitiesOnly=yes",
    "-o",
    "BatchMode=yes",
    "-o",
    "StrictHostKeyChecking=yes",
    "-o",
    `UserKnownHostsFile=${path.join(workDir, "known_hosts")}`
  ];
  execFileSync(
    "scp",
    [
      "-P",
      String(ready.ssh.port),
      ...commonSsh,
      localUpload,
      `${ready.ssh.user}@${ready.ssh.host}:/workspace/scp-upload.txt`
    ],
    { timeout: 30_000 }
  );
  const sftpBatch = path.join(workDir, "sftp.batch");
  const sftpLocal = path.join(workDir, "sftp-upload.txt");
  fs.writeFileSync(sftpLocal, `sftp-${marker}\n`);
  fs.writeFileSync(
    sftpBatch,
    `put ${sftpLocal} /workspace/sftp-upload.txt\n`
  );
  execFileSync(
    "sftp",
    [
      "-b",
      sftpBatch,
      "-P",
      String(ready.ssh.port),
      ...commonSsh,
      `${ready.ssh.user}@${ready.ssh.host}`
    ],
    { timeout: 30_000 }
  );
  assert.equal(
    remote(ready, "sha256sum /workspace/scp-upload.txt | awk '{print $1}'"),
    crypto.createHash("sha256").update(fs.readFileSync(localUpload)).digest("hex")
  );
  assert.equal(
    remote(ready, "sha256sum /workspace/sftp-upload.txt | awk '{print $1}'"),
    crypto.createHash("sha256").update(fs.readFileSync(sftpLocal)).digest("hex")
  );

  remote(
    ready,
    "nohup sh -c 'timeout 30 sh -c \"while :; do :; done\" & timeout 30 sh -c \"while :; do :; done\" & wait' >/dev/null 2>&1 &"
  );
  await page.waitForTimeout(8_000);
  const busy = await sessionFetch(
    page,
    `/api/v1/instances/${deploymentId}/metrics`
  );
  assert.equal(busy.status, 200);
  assert.equal(busy.payload.limits.vcpus, 8);
  assert.equal(busy.payload.limits.memory_mb, 16384);
  assert.ok(busy.payload.latest.cpu_percent > 1);
  assert.ok(busy.payload.latest.cpu_percent <= 100);
  summary.cpu_entitlement_percent = busy.payload.latest.cpu_percent;
  summary.memory_limit_mb = busy.payload.latest.memory_limit_mb;
  summary.storage_limit_bytes = busy.payload.latest.storage_limit_bytes;

  remote(
    ready,
    "nohup python3 -c 'import time,torch; d=torch.device(\"cuda:0\"); a=torch.randn((4096,4096),device=d,dtype=torch.float16); b=torch.randn((4096,4096),device=d,dtype=torch.float16); torch.cuda.synchronize(); end=time.time()+60; exec(\"while time.time()<end:\\n    (a@b).sum()\\n    torch.cuda.synchronize()\")' >/dev/null 2>&1 &"
  );
  await page.waitForTimeout(20_000);
  const gpuBusy = await sessionFetch(
    page,
    `/api/v1/instances/${deploymentId}/metrics`
  );
  assert.equal(gpuBusy.status, 200);
  const gpu = gpuBusy.payload.gpu[0];
  assert.equal(gpu.utilization_status, "measured");
  assert.ok(gpu.utilization_percent > 0);
  assert.ok(gpu.vram_used_mb > 128);
  summary.gpu_workload = {
    utilization_status: gpu.utilization_status,
    utilization_percent: gpu.utilization_percent,
    vram_used_mb: gpu.vram_used_mb,
    power_draw_w: gpu.power_draw_w,
    temperature_c: gpu.temperature_c,
    compute_process_count: gpu.compute_process_count
  };

  await Promise.all([
    page.waitForResponse(
      (response) =>
        response.url().endsWith(`/${deploymentId}/stop`) &&
        response.request().method() === "POST"
    ),
    page.getByRole("button", { name: "Stop", exact: true }).click()
  ]);
  await waitStatus(page, deploymentId, ["STOPPED"]);
  await page.getByRole("button", { name: "Start", exact: true }).waitFor({
    timeout: 60_000
  });
  await Promise.all([
    page.waitForResponse(
      (response) =>
        response.url().endsWith(`/${deploymentId}/start`) &&
        response.request().method() === "POST"
    ),
    page.getByRole("button", { name: "Start", exact: true }).click()
  ]);
  ready = await waitStatus(page, deploymentId, ["READY"]);
  assert.equal(ready.ssh.host_key_fingerprint, fingerprint);
  const persisted = remote(ready, "cat /workspace/persist.txt");
  assert.match(persisted, new RegExp(marker));
  summary.stop_start = { ready: true, workspace_preserved: true, host_key_stable: true };

  await Promise.all([
    page.waitForResponse(
      (response) =>
        response.url().endsWith(`/${deploymentId}/restart`) &&
        response.request().method() === "POST"
    ),
    page.getByRole("button", { name: "Restart", exact: true }).click()
  ]);
  await waitStatus(
    page,
    deploymentId,
    ["STOPPING", "STOPPED", "STARTING"],
    30_000
  );
  ready = await waitStatus(page, deploymentId, ["READY"]);
  assert.equal(ready.ssh.host_key_fingerprint, fingerprint);
  summary.restart = { ready: true, host_key_stable: true };

  await page.getByRole("button", { name: "Terminate", exact: true }).click();
  await page.getByLabel(/I understand that all files/).check();
  await page.locator("#terminate-name").fill(name);
  await page
    .getByRole("button", { name: "Terminate permanently", exact: true })
    .click();
  await waitStatus(page, deploymentId, ["TERMINATED"]);
  summary.terminated = true;
  console.log(JSON.stringify(summary, null, 2));
} finally {
  await browser.close();
}
