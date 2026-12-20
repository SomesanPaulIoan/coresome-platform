import assert from "node:assert/strict";
import crypto from "node:crypto";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { spawnSync } from "node:child_process";
import { fileURLToPath } from "node:url";
import { chromium } from "@playwright/test";

const repoRoot = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../..");
const base = (process.env.CORESOME_PHASE5_PUBLIC_URL ?? "https://coresome.eu").replace(/\/$/, "");
const accountPath = process.env.CORESOME_PHASE5_CUSTOMER_ACCOUNT ?? "/tmp/coresome-phase3a-accounts-5ed72a7/a.account.json";
const outputPath = process.env.CORESOME_PHASE5_PUBLIC_SSH_OUTPUT ?? path.join(repoRoot, "docs", "evidence", "phase5", "domain-public-ssh-regression.json");
const account = JSON.parse(fs.readFileSync(accountPath, "utf8"));
const expectedIngressFingerprint = "SHA256:Vbg88RcVOIZkrmitYPiandl5J81QOfz4J90aIQZdtUs";
const host = "coresome.eu";
const port = 2222;

const evidence = {
  phase: "5-domain-public-ssh-regression",
  credentials_recorded: false,
  one_time_routes_recorded: false,
  passed: false,
  public_host: host,
  public_port: port,
  checks: {},
  cleanup: {},
};

const tempDir = fs.mkdtempSync(path.join(os.tmpdir(), "coresome-domain-public-ssh-"));
const keyFile = path.join(tempDir, "customer_ed25519");
const knownHosts = path.join(tempDir, "known_hosts");
const uploadSource = path.join(tempDir, "scp-source.txt");
const uploadDownload = path.join(tempDir, "scp-download.txt");
const sftpSource = path.join(tempDir, "sftp-source.txt");
const sftpDownload = path.join(tempDir, "sftp-download.txt");
const sftpBatch = path.join(tempDir, "sftp.batch");
fs.writeFileSync(uploadSource, `Coresome public SSH SCP verification ${Date.now()}\n`, { mode: 0o600 });
fs.writeFileSync(sftpSource, `Coresome public SSH SFTP verification ${Date.now()}\n`, { mode: 0o600 });

function run(command, args, options = {}) {
  return spawnSync(command, args, {
    encoding: "utf8",
    timeout: 60_000,
    maxBuffer: 8 * 1024 * 1024,
    ...options,
  });
}

function localMiners() {
  const result = run("docker", ["ps", "--filter", "name=coresome-pearl", "--format", "{{.Names}}|{{.ID}}"]);
  assert.equal(result.status, 0, result.stderr);
  const miners = {};
  for (const line of result.stdout.trim().split("\n")) {
    if (!line.includes("|")) continue;
    const [name, id] = line.split("|");
    miners[name] = id;
  }
  return miners;
}

const browser = await chromium.launch({
  executablePath: process.env.CORESOME_CHROME ?? "/usr/bin/google-chrome",
  headless: true,
  args: ["--no-sandbox", "--no-proxy-server"],
});
let context = null;
let page = null;
let deploymentId = "";
let keyId = "";
let keyRevoked = false;
let terminated = false;
const minersBefore = localMiners();

async function sessionFetch(pathname, options = {}) {
  let lastError = null;
  for (let attempt = 0; attempt < 5; attempt += 1) {
    try {
      return await page.evaluate(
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
              ...(options.method && options.method !== "GET" ? { "X-CSRF-Token": decodeURIComponent(csrf) } : {}),
            },
            body: options.body ? JSON.stringify(options.body) : undefined,
          });
          const payload = await response.json().catch(() => ({}));
          return { status: response.status, payload };
        },
        { pathname, options },
      );
    } catch (error) {
      lastError = error;
      if (attempt < 4) await page.waitForTimeout(750 * (attempt + 1));
    }
  }
  throw lastError;
}

async function login() {
  await page.goto(`${base}/login`, { waitUntil: "domcontentloaded", timeout: 30_000 });
  await page.locator('input[type="email"]').fill(account.email);
  await page.locator('input[type="password"]').fill(account.password);
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await page.waitForURL("**/dashboard**", { timeout: 30_000 });
}

async function waitStatus(accepted, timeoutMs = 420_000) {
  const deadline = Date.now() + timeoutMs;
  let last = null;
  while (Date.now() < deadline) {
    const current = await sessionFetch(`/api/v1/instances/${encodeURIComponent(deploymentId)}`);
    if (current.status === 200) {
      last = current.payload;
      if (accepted.includes(last.status)) return last;
      if (last.status === "FAILED") throw new Error(`deployment failed: ${last.status_reason || "unknown"}`);
    }
    await page.waitForTimeout(1000);
  }
  throw new Error(`status timeout: ${last?.status ?? "unknown"}`);
}

function sshArgs(extra = []) {
  return [
    ...extra,
    "-p", String(port),
    "-i", keyFile,
    "-o", "IdentitiesOnly=yes",
    "-o", "BatchMode=yes",
    "-o", "StrictHostKeyChecking=yes",
    "-o", `UserKnownHostsFile=${knownHosts}`,
    "-o", "LogLevel=ERROR",
  ];
}

function scpArgs(localPath, remotePath) {
  return [
    "-P", String(port),
    "-i", keyFile,
    "-o", "IdentitiesOnly=yes",
    "-o", "BatchMode=yes",
    "-o", "StrictHostKeyChecking=yes",
    "-o", `UserKnownHostsFile=${knownHosts}`,
    "-o", "LogLevel=ERROR",
    localPath,
    remotePath,
  ];
}

async function retrySsh(operation, attempts = 8) {
  let last = null;
  for (let attempt = 0; attempt < attempts; attempt += 1) {
    last = operation();
    if (last.status === 0) return last;
    await new Promise((resolve) => setTimeout(resolve, 2000));
  }
  return last;
}

try {
  context = await browser.newContext({ viewport: { width: 1440, height: 1000 } });
  page = await context.newPage();
  await login();

  let billing = await sessionFetch("/api/v1/billing/summary");
  if (Number(billing.payload.balance_usd ?? 0) < 5) {
    const topup = await sessionFetch("/api/v1/billing/topup", { method: "POST", body: { amount_usd: 50 } });
    assert.equal(topup.status, 201, JSON.stringify(topup.payload));
  }

  const keygen = run("ssh-keygen", ["-q", "-t", "ed25519", "-N", "", "-f", keyFile]);
  assert.equal(keygen.status, 0, keygen.stderr);
  const publicKey = fs.readFileSync(`${keyFile}.pub`, "utf8").trim();
  const keyName = `phase5-domain-ssh-${Date.now()}`;
  const added = await sessionFetch("/api/v1/account/ssh-keys", {
    method: "POST",
    body: { name: keyName, public_key: publicKey },
  });
  assert.equal(added.status, 201, JSON.stringify(added.payload));
  keyId = String(added.payload.id ?? "");
  assert.ok(keyId, "registered key id is missing");

  const offersResponse = await fetch(`${base}/api/v1/public/offers`);
  assert.equal(offersResponse.status, 200);
  const offers = (await offersResponse.json()).offers;
  const offer = offers.find((item) => item.model === "NVIDIA GeForce RTX 4090" && item.available_count >= 1);
  assert.ok(offer, "no available RTX 4090 offer");
  const query = new URLSearchParams({ offer_id: offer.id, template_id: "ubuntu-cuda", gpu_count: "1", storage_gb: "20" });
  const quoteResponse = await fetch(`${base}/api/v1/public/pricing/quote?${query}`);
  assert.equal(quoteResponse.status, 200);
  const quote = await quoteResponse.json();
  const created = await sessionFetch("/api/v1/instances", {
    method: "POST",
    headers: { "Idempotency-Key": `phase5-domain-ssh-${crypto.randomUUID()}` },
    body: {
      name: `phase5-domain-ssh-${Date.now()}`,
      offer_id: offer.id,
      template_id: "ubuntu-cuda",
      gpu_count: 1,
      storage_gb: 20,
      ssh_key_id: keyId,
      expected_pricing_version: quote.pricing_version,
      expected_policy_version: quote.policy_version,
      expected_hourly_usd: quote.totals.per_hour_usd,
      confirm_price_change: false,
      env: {},
    },
  });
  assert.equal(created.status, 202, JSON.stringify(created.payload));
  deploymentId = created.payload.id;
  const ready = await waitStatus(["READY"]);
  const connection = ready.public_ssh;
  assert.ok(connection?.available, JSON.stringify(connection));
  assert.equal(connection.host, host);
  assert.equal(connection.port, port);
  assert.match(connection.user, /^cs-[0-9a-f]{20}$/);
  assert.equal(connection.host_key_fingerprint, expectedIngressFingerprint);
  assert.ok(connection.workload_host_key_fingerprint);
  assert.match(connection.command, /@coresome\.eu$/);
  assert.match(connection.scp_example, /coresome\.eu:/);
  assert.match(connection.sftp_command, /coresome\.eu$/);
  assert.match(connection.vs_code_config, /HostName coresome\.eu/);
  assert.doesNotMatch(JSON.stringify(connection), /31\.97\.46\.227/);

  const scan = run("ssh-keyscan", ["-T", "15", "-p", String(port), "-t", "ed25519", host]);
  assert.equal(scan.status, 0, scan.stderr);
  const scannedLine = scan.stdout.split("\n").find((line) => line.includes(" ssh-ed25519 "));
  assert.ok(scannedLine, "ssh-keyscan did not return an Ed25519 host key");
  const fingerprint = run("ssh-keygen", ["-lf", "-", "-E", "sha256"], { input: `${scannedLine}\n` });
  assert.equal(fingerprint.status, 0, fingerprint.stderr);
  assert.match(fingerprint.stdout, new RegExp(expectedIngressFingerprint.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")));
  fs.writeFileSync(knownHosts, `${scannedLine.trim()}\n`, { mode: 0o600 });
  evidence.checks.host_key_verified = true;

  const remote = `${connection.user}@${host}`;
  const direct = await retrySsh(() => run("ssh", [
    ...sshArgs(),
    remote,
    "printf 'CORESOME_PUBLIC_SSH_OK\\n'; nvidia-smi --query-gpu=uuid,name --format=csv,noheader",
  ]));
  assert.equal(direct.status, 0, direct.stderr);
  assert.match(direct.stdout, /CORESOME_PUBLIC_SSH_OK/);
  assert.match(direct.stdout, /GPU-[0-9a-f-]+, NVIDIA GeForce RTX 4090/i);
  evidence.checks.authenticated_ssh = true;
  evidence.checks.single_gpu_visible = true;

  const pty = run("ssh", [
    ...sshArgs(["-tt"]),
    remote,
    "printf 'CORESOME_PUBLIC_PTY_OK\\n'; tty",
  ]);
  assert.equal(pty.status, 0, pty.stderr);
  assert.match(pty.stdout, /CORESOME_PUBLIC_PTY_OK/);
  assert.match(pty.stdout, /\/dev\/pts\//);
  evidence.checks.pty_session = true;

  const scpUpload = run("scp", [...scpArgs(uploadSource, `${remote}:/workspace/phase5-public-ssh-upload.txt`)]);
  assert.equal(scpUpload.status, 0, scpUpload.stderr);
  const scpDownload = run("scp", [...scpArgs(`${remote}:/workspace/phase5-public-ssh-upload.txt`, uploadDownload)]);
  assert.equal(scpDownload.status, 0, scpDownload.stderr);
  assert.deepEqual(fs.readFileSync(uploadDownload), fs.readFileSync(uploadSource));
  evidence.checks.scp_upload_download = true;

  fs.writeFileSync(
    sftpBatch,
    `put ${sftpSource} /workspace/phase5-public-ssh-sftp.txt\nget /workspace/phase5-public-ssh-sftp.txt ${sftpDownload}\n`,
    { mode: 0o600 },
  );
  const sftp = run("sftp", [
    "-P", String(port),
    "-i", keyFile,
    "-o", "IdentitiesOnly=yes",
    "-o", "BatchMode=yes",
    "-o", "StrictHostKeyChecking=yes",
    "-o", `UserKnownHostsFile=${knownHosts}`,
    "-o", "LogLevel=ERROR",
    "-b", sftpBatch,
    remote,
  ]);
  assert.equal(sftp.status, 0, sftp.stderr);
  assert.deepEqual(fs.readFileSync(sftpDownload), fs.readFileSync(sftpSource));
  evidence.checks.sftp_upload_download = true;

  const deniedForward = run("ssh", [
    "-N",
    ...sshArgs(["-o", "ExitOnForwardFailure=yes"]),
    "-R", "22990:127.0.0.1:22",
    remote,
  ], { timeout: 10_000 });
  assert.notEqual(deniedForward.status, 0);
  assert.match(`${deniedForward.stdout}${deniedForward.stderr}`, /forwarding|prohibited/i);
  evidence.checks.forwarding_denied = true;

  await page.goto(`${base}/dashboard/instances/${encodeURIComponent(deploymentId)}`, { waitUntil: "domcontentloaded", timeout: 30_000 });
  await page.locator(".ssh-card").waitFor({ timeout: 45_000 });
  const ui = await page.locator(".ssh-card").innerText();
  assert.match(ui, /coresome\.eu/);
  assert.match(ui, /-p 2222/);
  assert.match(ui, /scp -P 2222/);
  assert.match(ui, /sftp -P 2222/);
  assert.match(ui, /HostName coresome\.eu/);
  assert.match(ui, /SHA256:Vbg88RcVOIZkrmitYPiandl5J81QOfz4J90aIQZdtUs/);
  assert.doesNotMatch(ui, /31\.97\.46\.227/);
  evidence.checks.dashboard_domain_instructions = true;

  const duringMiners = localMiners();
  assert.equal(Object.keys(duringMiners).length, Object.keys(minersBefore).length - 1);
  for (const [name, id] of Object.entries(duringMiners)) {
    assert.equal(minersBefore[name], id, `unrelated miner changed: ${name}`);
  }
  const allocatedMinerNames = Object.keys(minersBefore).filter((name) => !(name in duringMiners));
  assert.equal(allocatedMinerNames.length, 1, "exactly one Rig 2 miner should be stopped");
  const allocatedMinerName = allocatedMinerNames[0];
  evidence.checks.unrelated_miners_preserved = true;

  const terminate = await sessionFetch(`/api/v1/instances/${encodeURIComponent(deploymentId)}/terminate`, {
    method: "POST",
    body: { acknowledge_data_loss: true },
  });
  assert.equal(terminate.status, 202, JSON.stringify(terminate.payload));
  await waitStatus(["TERMINATED"]);
  terminated = true;
  deploymentId = "";

  let restored = false;
  for (let attempt = 0; attempt < 60; attempt += 1) {
    const miners = localMiners();
    if (
      Object.keys(miners).sort().join("|") === Object.keys(minersBefore).sort().join("|") &&
      Object.entries(minersBefore).every(([name, id]) => name === allocatedMinerName || miners[name] === id) &&
      Boolean(miners[allocatedMinerName])
    ) {
      restored = true;
      break;
    }
    await new Promise((resolve) => setTimeout(resolve, 2000));
  }
  assert.equal(restored, true, "Rig 2 mining containers did not restore");
  evidence.checks.mining_restored = true;
  const publicStatusResponse = await fetch(`${base}/api/v1/public/status`);
  assert.equal(publicStatusResponse.status, 200);
  const publicStatus = await publicStatusResponse.json();
  assert.equal(publicStatus.fleet.currently_available_gpus, 20);
  assert.equal(publicStatus.fleet.reserved_or_rented_gpus, 0);
  evidence.checks.public_fleet_restored = true;

  const revoke = await sessionFetch(`/api/v1/account/ssh-keys/${encodeURIComponent(keyId)}`, { method: "DELETE" });
  assert.equal(revoke.status, 200, JSON.stringify(revoke.payload));
  assert.equal(revoke.payload.revoked, true);
  keyRevoked = true;
  keyId = "";
  evidence.checks.temporary_key_revoked = true;

  evidence.passed = Object.values(evidence.checks).every(Boolean);
  evidence.cleanup = { instance_terminated: true, mining_restored: true, temporary_key_revoked: true };
} finally {
  if (deploymentId && context && page) {
    try {
      await sessionFetch(`/api/v1/instances/${encodeURIComponent(deploymentId)}/terminate`, {
        method: "POST",
        body: { acknowledge_data_loss: true },
      });
      await waitStatus(["TERMINATED"], 180_000);
      terminated = true;
      evidence.cleanup.instance_terminated = true;
    } catch (_) {
      evidence.cleanup.emergency_cleanup_failed = true;
    }
  }
  if (keyId && !keyRevoked && context && page) {
    try {
      const revoke = await sessionFetch(`/api/v1/account/ssh-keys/${encodeURIComponent(keyId)}`, { method: "DELETE" });
      keyRevoked = revoke.status === 200;
      evidence.cleanup.temporary_key_revoked = keyRevoked;
    } catch (_) {
      evidence.cleanup.key_cleanup_failed = true;
    }
  }
  if (context) await context.close().catch(() => undefined);
  await browser.close();
  fs.mkdirSync(path.dirname(outputPath), { recursive: true, mode: 0o700 });
  fs.writeFileSync(outputPath, `${JSON.stringify(evidence, null, 2)}\n`, { mode: 0o600 });
  fs.rmSync(tempDir, { recursive: true, force: true });
}

assert.equal(terminated || !evidence.cleanup.instance_terminated, true);
assert.equal(evidence.passed, true, JSON.stringify(evidence));
console.log(JSON.stringify({ passed: true, checks: evidence.checks, cleanup: evidence.cleanup }));
