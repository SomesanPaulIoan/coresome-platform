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

function remote(deployment, command, extra = [], timeout = 60_000) {
  return execFileSync(
    "ssh",
    [...sshArgs(deployment, extra), command],
    {
      encoding: "utf8",
      timeout,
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
      offer.location === "Bistrița, Romania" &&
      offer.deployable
  );
  const siteD = offers.find(
    (offer) =>
      offer.model === "NVIDIA GeForce RTX 5080" &&
      offer.location === "Năsăud, Romania" &&
      offer.deployable
  );
  assert.ok(siteC && siteD, "qualified Bistrița and Năsăud offers are required");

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
  const fiveGpuCatalog = page.waitForResponse(
    (response) =>
      response.url().includes("/api/v1/public/templates") &&
      response.url().includes("gpu_count=5")
  );
  await page
    .locator(".quantity-picker .segmented button")
    .filter({ hasText: /^5$/ })
    .click();
  await fiveGpuCatalog;
  await page.getByRole("button", { name: "Continue" }).click();
  const disabledPytorch = page
    .locator(".template-option[disabled]")
    .filter({ hasText: "PyTorch + CUDA" });
  await disabledPytorch.waitFor();
  const disabledReason = await disabledPytorch.locator("small").innerText();
  assert.match(disabledReason, /exact host, GPU family, and GPU count/);
  summary.site_d_five_gpu_pytorch = {
    disabled: true,
    reason: disabledReason
  };

  await page.goto(`${BASE_URL}/deploy?offer=${encodeURIComponent(siteD.id)}`, {
    waitUntil: "networkidle"
  });
  const twoGpuCatalog = page.waitForResponse(
    (response) =>
      response.url().includes("/api/v1/public/templates") &&
      response.url().includes("gpu_count=2")
  );
  await page
    .locator(".quantity-picker .segmented button")
    .filter({ hasText: /^2$/ })
    .click();
  await twoGpuCatalog;
  await page.getByRole("button", { name: "Continue" }).click();
  const pytorch = page
    .locator(".template-option:not([disabled])")
    .filter({ hasText: "PyTorch + CUDA" });
  await pytorch.waitFor();
  summary.site_d_two_gpu_pytorch = {
    available: true,
    template_version: await pytorch.locator(".badge").innerText()
  };
  await pytorch.click();
  await page.getByRole("button", { name: "Continue" }).click();
  await page.locator(".included-package-grid").waitFor();
  await page
    .locator('[aria-label="Total local encrypted SSD value"]')
    .fill("100");
  const quote = await sessionFetch(
    page,
    `/api/v1/public/pricing/quote?offer_id=${encodeURIComponent(siteD.id)}&template_id=pytorch-cuda&gpu_count=2&storage_gb=100`
  );
  assert.equal(quote.status, 200);
  assert.equal(quote.payload.configuration.vcpus, 16);
  assert.equal(quote.payload.configuration.memory_gib, 32);
  assert.equal(quote.payload.configuration.included_storage_gib, 40);
  assert.equal(quote.payload.configuration.additional_storage_gib, 60);
  assert.ok(Math.abs(quote.payload.totals.per_hour_usd - 0.5425) < 1e-8);
  assert.ok(Math.abs(quote.payload.totals.per_minute_usd - 0.5425 / 60) < 1e-7);
  assert.ok(Math.abs(quote.payload.totals.per_24h_usd - 13.02) < 1e-8);
  assert.ok(Math.abs(quote.payload.totals.per_30d_usd - 390.6) < 1e-8);
  const gpuPrice = quote.payload.components.find((item) => item.id === "gpu");
  const additionalStorage = quote.payload.components.find(
    (item) => item.id === "additional_storage"
  );
  assert.ok(gpuPrice && additionalStorage);
  summary.pricing = {
    per_gpu_hour_usd: gpuPrice.unit_rate_usd,
    included_vcpus: quote.payload.configuration.vcpus,
    included_memory_gib: quote.payload.configuration.memory_gib,
    included_storage_gib: quote.payload.configuration.included_storage_gib,
    additional_storage_gib: quote.payload.configuration.additional_storage_gib,
    additional_storage_unit_gib_month_usd: additionalStorage.unit_rate_usd,
    additional_storage_month_usd: additionalStorage.cost_per_30d_usd,
    per_hour_usd: quote.payload.totals.per_hour_usd,
    per_minute_usd: quote.payload.totals.per_minute_usd,
    per_24h_usd: quote.payload.totals.per_24h_usd,
    per_30d_usd: quote.payload.totals.per_30d_usd
  };
  await page.getByRole("button", { name: "Continue" }).click();
  await page.locator("#instance-name").fill(name);
  const deployButton = page.getByRole("button", {
    name: "Deploy through scheduler"
  });
  await deployButton.waitFor();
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
  assert.equal(idleMetrics.payload.gpu.length, 2);
  summary.idle_gpus = idleMetrics.payload.gpu.map((item) => ({
    utilization_status: item.utilization_status,
    utilization_percent: item.utilization_percent,
    reported_utilization_percent: item.utilization_reported_percent,
    vram_used_mb: item.vram_used_mb,
    power_draw_w: item.power_draw_w,
    compute_process_count: item.compute_process_count,
    reason: item.utilization_reason
  }));
  for (const idleGpu of summary.idle_gpus) {
    if (
      idleGpu.reported_utilization_percent >= 95 &&
      idleGpu.vram_used_mb <= 128 &&
      idleGpu.power_draw_w <= 80 &&
      idleGpu.compute_process_count === 0
    ) {
      assert.equal(idleGpu.utilization_status, "unreliable");
      assert.equal(idleGpu.utilization_percent, null);
    }
  }

  const marker = `persist-${Date.now()}`;
  const shellVersions = remote(
    ready,
    "printf '%s\\n' \"$CORESOME_INSTANCE_ID\" > /workspace/persist.txt; " +
      `printf '%s\\n' '${marker}' >> /workspace/persist.txt; ` +
      "python --version; python3 --version; pip --version; " +
      "python -m pip check"
  );
  assert.match(shellVersions, /Python 3\.12\./);
  assert.match(shellVersions, /pip 25\.1\.1/);
  assert.match(shellVersions, /No broken requirements found\./);

  const installed = remote(
    ready,
    "python -c 'import importlib.metadata as m, torch, numpy, transformers, accelerate; " +
      "assert torch.__version__ == \"2.10.0+cu128\"; assert torch.cuda.device_count() == 2; " +
      "print(torch.__version__, m.version(\"numpy\"), m.version(\"transformers\"), m.version(\"accelerate\"))'"
  );
  assert.match(installed, /^2\.10\.0\+cu128 2\.5\.5 5\.27\.1 1\.16\.0$/m);
  summary.preinstalled = {
    torch: "2.10.0+cu128",
    numpy: "2.5.5",
    transformers: "5.27.1",
    accelerate: "1.16.0",
    gpu_count: 2
  };

  remote(
    ready,
    "python -m venv --system-site-packages /workspace/e2e-env && " +
      "/workspace/e2e-env/bin/pip install --quiet --disable-pip-version-check cowsay==6.1 && " +
      "/workspace/e2e-env/bin/python -c 'import torch, numpy, transformers, accelerate, cowsay; " +
      "assert torch.cuda.device_count() == 2; print(\"workspace-venv-ok\")'",
    [],
    180_000
  );
  summary.workspace_venv = "passed";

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
  assert.equal(busy.payload.limits.vcpus, 16);
  assert.equal(busy.payload.limits.memory_mb, 32768);
  assert.ok(busy.payload.latest.cpu_percent > 5);
  assert.ok(busy.payload.latest.cpu_percent <= 25);
  summary.cpu_entitlement_percent = busy.payload.latest.cpu_percent;
  summary.vcpu_entitlement = busy.payload.limits.vcpus;
  summary.memory_limit_mb = busy.payload.latest.memory_limit_mb;
  summary.storage_limit_bytes = busy.payload.latest.storage_limit_bytes;

  for (const index of [0, 1]) {
    remote(
      ready,
      `nohup python3 -c 'import time,torch; d=torch.device("cuda:${index}"); ` +
        "a=torch.randn((4096,4096),device=d,dtype=torch.float16); " +
        "b=torch.randn((4096,4096),device=d,dtype=torch.float16); " +
        "torch.cuda.synchronize(); end=time.time()+60; " +
        "exec(\"while time.time()<end:\\n    (a@b).sum()\\n    torch.cuda.synchronize()\")' " +
        ">/dev/null 2>&1 &"
    );
  }
  await page.waitForTimeout(20_000);
  const gpuBusy = await sessionFetch(
    page,
    `/api/v1/instances/${deploymentId}/metrics`
  );
  assert.equal(gpuBusy.status, 200);
  assert.equal(gpuBusy.payload.gpu.length, 2);
  const gpu = gpuBusy.payload.gpu[0];
  assert.equal(gpu.utilization_status, "measured");
  assert.ok(gpu.utilization_percent > 0);
  assert.ok(gpu.vram_used_mb > 128);
  summary.gpu_workloads = gpuBusy.payload.gpu.map((item) => ({
    utilization_status: item.utilization_status,
    utilization_percent: item.utilization_percent,
    vram_used_mb: item.vram_used_mb,
    power_draw_w: item.power_draw_w,
    temperature_c: item.temperature_c,
    compute_process_count: item.compute_process_count
  }));

  const qwenOutput = remote(
    ready,
    "python /opt/coresome/examples/multigpu_chat.py " +
      "--model Qwen/Qwen2.5-7B-Instruct --max-new-tokens 24",
    [],
    900_000
  );
  const qwenJsonStart = qwenOutput.lastIndexOf("\n{");
  assert.ok(qwenJsonStart >= 0, "Qwen example returned no JSON summary");
  const qwen = JSON.parse(qwenOutput.slice(qwenJsonStart + 1));
  assert.equal(qwen.dtype, "bfloat16");
  assert.ok(qwen.generated_output_tokens > 0);
  assert.ok(qwen.tokens_per_second > 0);
  assert.ok(qwen.model_vram_allocated_mib["0"] > 1024);
  assert.ok(qwen.model_vram_allocated_mib["1"] > 1024);
  summary.qwen = {
    model: qwen.model,
    dtype: qwen.dtype,
    generated_output_tokens: qwen.generated_output_tokens,
    tokens_per_second: qwen.tokens_per_second,
    model_vram_allocated_mib: qwen.model_vram_allocated_mib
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
  assert.match(
    remote(
      ready,
      "/workspace/e2e-env/bin/python -c 'import cowsay, torch, transformers; " +
        "assert torch.cuda.device_count() == 2; print(\"venv-preserved\")'"
    ),
    /venv-preserved/
  );
  const cacheBytes = Number(
    remote(
      ready,
      "du -sb /workspace/.cache/huggingface | awk '{print $1}'"
    )
  );
  assert.ok(cacheBytes > 10 * 1024 ** 3);
  summary.stop_start = {
    ready: true,
    workspace_preserved: true,
    venv_preserved: true,
    model_cache_bytes: cacheBytes,
    host_key_stable: true
  };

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
  assert.match(
    remote(
      ready,
      "cat /workspace/persist.txt && /workspace/e2e-env/bin/python -c " +
        "'import cowsay, torch, transformers; assert torch.cuda.device_count() == 2; " +
        "print(\"restart-preserved\")'"
    ),
    /restart-preserved/
  );
  summary.restart = {
    ready: true,
    workspace_preserved: true,
    venv_preserved: true,
    host_key_stable: true
  };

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
