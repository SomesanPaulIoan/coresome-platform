import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { execFileSync } from "node:child_process";
import { fileURLToPath } from "node:url";
import { chromium } from "@playwright/test";

const repoRoot = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../..");
const base = (process.env.CORESOME_PHASE5_PUBLIC_URL ?? "https://31.97.46.227:8443").replace(/\/$/, "");
const accountA = JSON.parse(fs.readFileSync(process.env.CORESOME_PHASE5_ACCOUNT_A ?? "/tmp/coresome-phase3a-accounts-5ed72a7/a.account.json", "utf8"));
const accountB = JSON.parse(fs.readFileSync(process.env.CORESOME_PHASE5_ACCOUNT_B ?? "/tmp/coresome-phase3a-accounts-5ed72a7/b.account.json", "utf8"));
const outputPath = process.env.CORESOME_PHASE5_FLEET_OUTPUT ?? path.join(repoRoot, "docs", "evidence", "phase5", "fleet-live-validation.json");
const evidence = { phase: "5-fleet-live-validation", credentials_recorded: false, passed: false, scenarios: [], checks: {}, residual_instances: [] };
if (process.env.CORESOME_PHASE5_FLEET_RESUME === "1" && fs.existsSync(outputPath)) {
  const prior = JSON.parse(fs.readFileSync(outputPath, "utf8"));
  evidence.scenarios = Array.isArray(prior.scenarios) ? prior.scenarios : [];
  evidence.simulated_balance_before = prior.simulated_balance_before;
  evidence.mining_before = prior.mining_before;
}

async function sessionFetch(page, pathname, options = {}) {
  let lastError = null;
  for (let attempt = 0; attempt < 3; attempt += 1) {
    try {
      return await page.evaluate(async ({ pathname, options }) => {
        const csrf = document.cookie.split(";").map((part) => part.trim()).find((part) => part.startsWith("coresome_csrf="))?.split("=").slice(1).join("=") ?? "";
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
      }, { pathname, options });
    } catch (error) {
      lastError = error;
      if (attempt < 2) await page.waitForTimeout(750 * (attempt + 1));
    }
  }
  throw lastError;
}

async function login(page, account) {
  await page.goto(`${base}/login`, { waitUntil: "domcontentloaded", timeout: 30_000 });
  await page.locator('input[type="email"]').fill(account.email);
  await page.locator('input[type="password"]').fill(account.password);
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await page.waitForURL("**/dashboard**", { timeout: 30_000 });
}

function minerMap(rig) {
  const args = ["ps", "--filter", "name=coresome-pearl", "--format", "{{.Names}}|{{.ID}}"];
  const output = rig === "rig2"
    ? execFileSync("docker", args, { encoding: "utf8", timeout: 15_000 })
    : execFileSync("ssh", ["-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=yes", `coresome-${rig}`, `sudo -n docker ps --filter name=coresome-pearl --format '{{.Names}}|{{.ID}}'`], { encoding: "utf8", timeout: 15_000 });
  const result = {};
  for (const line of output.trim().split("\n")) {
    if (!line || !line.includes("|")) continue;
    const [name, id] = line.split("|");
    result[name] = id;
  }
  return result;
}

function allMiners() {
  return Object.fromEntries(["rig1", "rig2", "rig3", "rig4"].map((rig) => [rig, minerMap(rig)]));
}

async function waitStatus(page, deploymentId, accepted = ["READY"], timeoutMs = 360_000) {
  const deadline = Date.now() + timeoutMs;
  let last = null;
  while (Date.now() < deadline) {
    const current = await sessionFetch(page, `/api/v1/instances/${encodeURIComponent(deploymentId)}`);
    if (current.status === 200) {
      last = current.payload;
      if (accepted.includes(last.status)) return last;
      if (last.status === "FAILED") throw new Error(`deployment failed: ${last.status_reason || "unknown"}`);
    }
    await page.waitForTimeout(1000);
  }
  throw new Error(`status timeout: ${last?.status ?? "unknown"}`);
}

async function waitMiningCounts(expected, timeoutMs = 180_000) {
  const deadline = Date.now() + timeoutMs;
  let last = {};
  while (Date.now() < deadline) {
    last = allMiners();
    if (Object.entries(expected).every(([rig, count]) => Object.keys(last[rig]).length === count)) return last;
    await new Promise((resolve) => setTimeout(resolve, 2000));
  }
  throw new Error(`mining did not restore: ${JSON.stringify(Object.fromEntries(Object.entries(last).map(([k, v]) => [k, Object.keys(v).length])))}`);
}

async function quote(page, offerId, gpuCount) {
  const query = new URLSearchParams({ offer_id: offerId, template_id: "ubuntu-cuda", gpu_count: String(gpuCount), storage_gb: String(gpuCount * 20) });
  const result = await page.evaluate(async (url) => {
    const response = await fetch(url);
    return { status: response.status, payload: await response.json() };
  }, `${base}/api/v1/public/pricing/quote?${query}`);
  assert.equal(result.status, 200, JSON.stringify(result.payload));
  return result.payload;
}

async function deploy(page, offer, gpuCount, name) {
  const priced = await quote(page, offer.id, gpuCount);
  const created = await sessionFetch(page, "/api/v1/instances", {
    method: "POST",
    headers: { "Idempotency-Key": `phase5-fleet-${name}-${Date.now()}` },
    body: {
      name,
      offer_id: offer.id,
      template_id: "ubuntu-cuda",
      gpu_count: gpuCount,
      storage_gb: gpuCount * 20,
      ssh_key_id: "",
      expected_pricing_version: priced.pricing_version,
      expected_policy_version: priced.policy_version,
      expected_hourly_usd: priced.totals.per_hour_usd,
      confirm_price_change: false,
      env: {},
    },
  });
  assert.equal(created.status, 202, JSON.stringify(created.payload));
  return created.payload.id;
}

async function terminate(page, deploymentId) {
  const response = await sessionFetch(page, `/api/v1/instances/${encodeURIComponent(deploymentId)}/terminate`, {
    method: "POST",
    body: { acknowledge_data_loss: true },
  });
  assert.equal(response.status, 202, JSON.stringify(response.payload));
  await waitStatus(page, deploymentId, ["TERMINATED"]);
}

async function ensureSimulatedBalance(page) {
  let summary = await sessionFetch(page, "/api/v1/billing/summary");
  let balance = summary.payload.balance_usd;
  for (let i = 0; i < 3 && balance < 15; i += 1) {
    const topup = await sessionFetch(page, "/api/v1/billing/topup", { method: "POST", body: { amount_usd: 50 } });
    assert.equal(topup.status, 201, JSON.stringify(topup.payload));
    balance = topup.payload.balance_usd;
  }
  return balance;
}

const browser = await chromium.launch({ executablePath: process.env.CORESOME_CHROME ?? "/usr/bin/google-chrome", headless: true, args: ["--no-sandbox", "--no-proxy-server"] });

try {
  const contextA = await browser.newContext({ viewport: { width: 1440, height: 1000 } });
  const contextB = await browser.newContext({ viewport: { width: 1440, height: 1000 } });
  const pageA = await contextA.newPage();
  const pageB = await contextB.newPage();
  await login(pageA, accountA);
  await login(pageB, accountB);
  evidence.simulated_balance_before = await ensureSimulatedBalance(pageA);
  const offers = (await (await fetch(`${base}/api/v1/public/offers`)).json()).offers;
  const pick = (model, location) => {
    const offer = offers.find((item) => item.model === model && item.location === location);
    assert.ok(offer, `missing offer ${model} ${location}`);
    return offer;
  };
  const rig1 = pick("RTX 4080 Series", "Bistrița, Romania");
  const rig2 = pick("NVIDIA GeForce RTX 4090", "Bistrița, Romania");
  const rig3 = pick("NVIDIA GeForce RTX 5080", "Bistrița, Romania");
  const rig4 = pick("NVIDIA GeForce RTX 5080", "Năsăud, Romania");

  const baseline = await waitMiningCounts({ rig1: 4, rig2: 5, rig3: 6, rig4: 5 });
  evidence.mining_before = Object.fromEntries(Object.entries(baseline).map(([k, v]) => [k, Object.keys(v).length]));

  async function scenario({ name, rig, offer, count, lifecycle }) {
    const before = allMiners();
    let id = null;
    let terminated = false;
    try {
      id = await deploy(pageA, offer, count, name);
      let detail = await waitStatus(pageA, id, ["READY"]);
      assert.equal(detail.gpu.count, count);
      assert.equal(detail.gpu.models.reduce((sum, item) => sum + item.count, 0), count);
      const during = allMiners();
      const untouched = {};
      for (const other of ["rig1", "rig2", "rig3", "rig4"].filter((item) => item !== rig)) {
        assert.deepEqual(during[other], before[other]);
        untouched[other] = true;
      }
      const targetRemaining = Object.keys(during[rig]).length;
      let preservedMiningName = null;
      if (targetRemaining === 1) {
        const [nameLeft] = Object.keys(during[rig]);
        preservedMiningName = nameLeft;
        assert.equal(during[rig][nameLeft], before[rig][nameLeft]);
      } else {
        assert.equal(targetRemaining, 0);
      }

    if (name === "rig2-5gpu") {
      const denied = await sessionFetch(pageB, `/api/v1/instances/${encodeURIComponent(id)}`);
      assert.equal(denied.status, 404);
      const deniedGrant = await sessionFetch(pageB, `/api/v1/instances/${encodeURIComponent(id)}/workspace/grants`, { method: "POST", body: { tool: "files" } });
      assert.equal(deniedGrant.status, 404);
    }

    const readyAt = detail.ready_at;
    const result = { name, rig, gpu_count: count, deployment_id_prefix: id.slice(0, 8), status: detail.status, untouched_rigs: untouched, preserved_unallocated_miner: Boolean(preservedMiningName) };

    if (lifecycle === "stop-start-restart") {
      const stoppedResponse = await sessionFetch(pageA, `/api/v1/instances/${encodeURIComponent(id)}/stop`, { method: "POST", body: {} });
      assert.equal(stoppedResponse.status, 202);
      const stopped = await waitStatus(pageA, id, ["STOPPED"]);
      assert.equal(stopped.storage.gpu_released, true);
      await waitMiningCounts({ rig1: 4, rig2: 5, rig3: 6, rig4: 5 });
      let stoppedBilling = null;
      for (let i = 0; i < 30; i += 1) {
        const summary = await sessionFetch(pageA, "/api/v1/billing/summary");
        stoppedBilling = summary.payload;
        if (stoppedBilling.usage.some((item) => item.charge_kind === "STOPPED_STORAGE" && item.open)) break;
        await pageA.waitForTimeout(1000);
      }
      assert.ok(stoppedBilling.usage.some((item) => item.charge_kind === "STOPPED_STORAGE" && item.open));
      result.stopped_storage_open = true;
      result.stopped_rate_usd_hour = stoppedBilling.current_spending_rate_usd;

      const startResponse = await sessionFetch(pageA, `/api/v1/instances/${encodeURIComponent(id)}/start`, { method: "POST", body: {} });
      assert.equal(startResponse.status, 202);
      const restarted = await waitStatus(pageA, id, ["READY"]);
      assert.ok(restarted.ready_at && restarted.ready_at !== readyAt, `${restarted.ready_at} did not advance from ${readyAt}`);
      result.stop_start_ready_at_advanced = true;
    } else if (lifecycle === "restart") {
      const restartResponse = await sessionFetch(pageA, `/api/v1/instances/${encodeURIComponent(id)}/restart`, { method: "POST", body: {} });
      assert.equal(restartResponse.status, 202, JSON.stringify(restartResponse.payload));
      const deadline = Date.now() + 240_000;
      let restarted = null;
      while (Date.now() < deadline) {
        const current = await sessionFetch(pageA, `/api/v1/instances/${encodeURIComponent(id)}`);
        restarted = current.payload;
        if (restarted.status === "READY" && restarted.ready_at && restarted.ready_at !== readyAt) break;
        await pageA.waitForTimeout(1500);
      }
      assert.ok(restarted && restarted.status === "READY" && restarted.ready_at && restarted.ready_at !== readyAt);
      result.restart_ready_at_advanced = true;
    }

      await terminate(pageA, id);
      terminated = true;
      await waitMiningCounts({ rig1: 4, rig2: 5, rig3: 6, rig4: 5 });
      result.terminated = true;
      result.mining_restored = true;
      evidence.scenarios.push(result);
    } finally {
      if (id && !terminated) {
        try {
          await terminate(pageA, id);
        } finally {
          await waitMiningCounts({ rig1: 4, rig2: 5, rig3: 6, rig4: 5 });
        }
      }
    }
  }

  const completed = new Set(evidence.scenarios.map((item) => item.name));
  for (const definition of [
    { name: "rig1-4gpu", rig: "rig1", offer: rig1, count: 4, lifecycle: "restart" },
    { name: "rig2-4gpu-preservation", rig: "rig2", offer: rig2, count: 4, lifecycle: "terminate" },
    { name: "rig2-5gpu", rig: "rig2", offer: rig2, count: 5, lifecycle: "stop-start-restart" },
    { name: "rig3-6gpu", rig: "rig3", offer: rig3, count: 6, lifecycle: "terminate" },
    { name: "rig4-5gpu", rig: "rig4", offer: rig4, count: 5, lifecycle: "terminate" },
  ]) {
    if (!completed.has(definition.name)) await scenario(definition);
  }

  const finalMiners = await waitMiningCounts({ rig1: 4, rig2: 5, rig3: 6, rig4: 5 });
  evidence.final_mining = Object.fromEntries(Object.entries(finalMiners).map(([k, v]) => [k, Object.keys(v).length]));
  const instances = await sessionFetch(pageA, "/api/v1/instances");
  const active = (instances.payload.instances ?? []).filter((item) => ["REQUESTING", "PROVISIONING", "READY", "STOPPING", "STOPPED", "STARTING", "TERMINATING", "INTERRUPTED"].includes(item.status));
  evidence.residual_instances = active.map((item) => ({ id_prefix: item.id.slice(0, 8), status: item.status }));
  evidence.checks = {
    all_four_hosts_exercised: new Set(evidence.scenarios.map((item) => item.rig)).size === 4,
    all_twenty_gpus_exercised_sequentially: evidence.scenarios.reduce((sum, item) => sum + item.gpu_count, 0) >= 20,
    rig2_four_gpu_preserved_fifth_miner: evidence.scenarios.some((item) => item.name === "rig2-4gpu-preservation" && item.preserved_unallocated_miner),
    unrelated_rig_container_ids_preserved: evidence.scenarios.every((item) => Object.values(item.untouched_rigs).every(Boolean)),
    stop_start_restart_verified: evidence.scenarios.some((item) => item.stop_start_ready_at_advanced) && evidence.scenarios.some((item) => item.restart_ready_at_advanced),
    stopped_storage_billing_verified: evidence.scenarios.some((item) => item.stopped_storage_open),
    cross_account_denial_verified: evidence.scenarios.some((item) => item.name === "rig2-5gpu"),
    final_20_20_mining: Object.values(evidence.final_mining).reduce((a, b) => a + b, 0) === 20,
    zero_residual_instances: active.length === 0,
  };
  evidence.passed = Object.values(evidence.checks).every(Boolean);
  await contextA.close();
  await contextB.close();
} finally {
  await browser.close();
  fs.mkdirSync(path.dirname(outputPath), { recursive: true, mode: 0o700 });
  fs.writeFileSync(outputPath, JSON.stringify(evidence, null, 2) + "\n", { mode: 0o600 });
}

assert.equal(evidence.passed, true, JSON.stringify(evidence.checks));
console.log(JSON.stringify({ passed: true, checks: evidence.checks, scenarios: evidence.scenarios.map((item) => item.name) }));
