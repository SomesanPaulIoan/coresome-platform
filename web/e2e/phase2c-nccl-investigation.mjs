import fs from "node:fs";
import path from "node:path";
import { chromium } from "@playwright/test";

const base = process.env.CORESOME_E2E_URL ?? "http://100.119.169.43:8443";
const account = JSON.parse(
  fs.readFileSync(process.env.CORESOME_E2E_ACCOUNT_A, "utf8")
);
const workDir = process.env.CORESOME_NCCL_WORKDIR;
const gpuCount = Number(process.env.CORESOME_NCCL_GPUS ?? "2");
const location =
  process.env.CORESOME_NCCL_LOCATION ?? "EU West · Site D";
if (!Number.isInteger(gpuCount) || gpuCount < 2 || gpuCount > 3) {
  throw new Error("CORESOME_NCCL_GPUS must be 2 or 3");
}
fs.mkdirSync(workDir, { recursive: true, mode: 0o700 });
const browser = await chromium.launch({
  executablePath: process.env.CORESOME_CHROME ?? "/usr/bin/google-chrome",
  headless: true,
  args: ["--no-sandbox"]
});
const context = await browser.newContext({ viewport: { width: 1440, height: 1000 } });
const page = await context.newPage();

async function sessionFetch(pathname, options = {}) {
  return page.evaluate(async ({ pathname, options }) => {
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
        ...(options.headers ?? {}),
        ...(options.method && options.method !== "GET"
          ? { "X-CSRF-Token": decodeURIComponent(csrf) }
          : {})
      },
      body: options.body ? JSON.stringify(options.body) : undefined
    });
    return { status: response.status, payload: await response.json().catch(() => ({})) };
  }, { pathname, options });
}

async function waitStatus(id, accepted) {
  for (let i = 0; i < 240; i += 1) {
    const result = await sessionFetch(`/api/v1/instances/${id}`);
    if (result.status === 200 && accepted.includes(result.payload.status)) return result.payload;
    await page.waitForTimeout(1000);
  }
  throw new Error("status timeout");
}

const probe = String.raw`import json
import os
import time

import torch
import torch.distributed as dist

rank = int(os.environ["LOCAL_RANK"])
world = int(os.environ["WORLD_SIZE"])
torch.cuda.set_device(rank)
dist.init_process_group("nccl")

peer = []
for left in range(world):
    row = []
    for right in range(world):
        try:
            row.append(bool(torch.cuda.can_device_access_peer(left, right)))
        except Exception:
            row.append(None)
    peer.append(row)

size_bytes = 64 * 1024 * 1024
buffer = torch.ones(size_bytes // 4, dtype=torch.float32, device=f"cuda:{rank}")
for _ in range(5):
    dist.all_reduce(buffer)
torch.cuda.synchronize()
dist.barrier()
started = time.perf_counter()
for _ in range(30):
    dist.all_reduce(buffer)
torch.cuda.synchronize()
elapsed = time.perf_counter() - started
dist.barrier()
if rank == 0:
    affinity = sorted(os.sched_getaffinity(0))
    payload = {
        "world_size": world,
        "devices": [torch.cuda.get_device_name(index) for index in range(world)],
        "peer_access": peer,
        "cpu_affinity_min": affinity[0],
        "cpu_affinity_max": affinity[-1],
        "cpu_affinity_count": len(affinity),
        "buffer_bytes": size_bytes,
        "iterations": 30,
        "elapsed_s": elapsed,
        "all_reduce_gib_s": size_bytes * 30 / elapsed / (1024 ** 3),
        "nccl_env": {
            key: value
            for key, value in sorted(os.environ.items())
            if key.startswith("NCCL_")
        },
    }
    print("RESULT_JSON " + json.dumps(payload, sort_keys=True))
dist.destroy_process_group()
`;

const runner = `#!/bin/bash
set -u
mkdir -p /workspace/nccl-results
NCCL_DEBUG=INFO NCCL_DEBUG_SUBSYS=INIT,GRAPH,NET torchrun --nproc_per_node=${gpuCount} /workspace/nccl_probe.py > /workspace/nccl-results/default.log 2>&1; echo "EXIT:$?" >> /workspace/nccl-results/default.log
NCCL_P2P_DISABLE=1 NCCL_DEBUG=INFO NCCL_DEBUG_SUBSYS=INIT,GRAPH,NET torchrun --nproc_per_node=${gpuCount} /workspace/nccl_probe.py > /workspace/nccl-results/p2p_disabled.log 2>&1; echo "EXIT:$?" >> /workspace/nccl-results/p2p_disabled.log
NCCL_SHM_DISABLE=1 NCCL_DEBUG=INFO NCCL_DEBUG_SUBSYS=INIT,GRAPH,NET torchrun --nproc_per_node=${gpuCount} /workspace/nccl_probe.py > /workspace/nccl-results/shm_disabled.log 2>&1; echo "EXIT:$?" >> /workspace/nccl-results/shm_disabled.log
NCCL_ALGO=Ring NCCL_PROTO=Simple NCCL_DEBUG=INFO NCCL_DEBUG_SUBSYS=INIT,GRAPH,NET torchrun --nproc_per_node=${gpuCount} /workspace/nccl_probe.py > /workspace/nccl-results/ring_simple.log 2>&1; echo "EXIT:$?" >> /workspace/nccl-results/ring_simple.log
NCCL_ALGO=Tree NCCL_PROTO=Simple NCCL_DEBUG=INFO NCCL_DEBUG_SUBSYS=INIT,GRAPH,NET torchrun --nproc_per_node=${gpuCount} /workspace/nccl_probe.py > /workspace/nccl-results/tree_simple.log 2>&1; echo "EXIT:$?" >> /workspace/nccl-results/tree_simple.log
NCCL_P2P_DISABLE=1 NCCL_ALGO=Ring NCCL_PROTO=Simple NCCL_DEBUG=INFO NCCL_DEBUG_SUBSYS=INIT,GRAPH,NET torchrun --nproc_per_node=${gpuCount} /workspace/nccl_probe.py > /workspace/nccl-results/p2p_disabled_ring.log 2>&1; echo "EXIT:$?" >> /workspace/nccl-results/p2p_disabled_ring.log
taskset -c 12-17,36-41 env NCCL_DEBUG=INFO NCCL_DEBUG_SUBSYS=INIT,GRAPH,NET torchrun --nproc_per_node=${gpuCount} /workspace/nccl_probe.py > /workspace/nccl-results/numa_affinity.log 2>&1; echo "EXIT:$?" >> /workspace/nccl-results/numa_affinity.log
taskset -c 12-17,36-41 env NCCL_P2P_DISABLE=1 NCCL_DEBUG=INFO NCCL_DEBUG_SUBSYS=INIT,GRAPH,NET torchrun --nproc_per_node=${gpuCount} /workspace/nccl_probe.py > /workspace/nccl-results/numa_affinity_p2p_disabled.log 2>&1; echo "EXIT:$?" >> /workspace/nccl-results/numa_affinity_p2p_disabled.log
printf 'NCCL_%s\\n' 'MATRIX_DONE'
date -u +%FT%TZ > /workspace/nccl-investigation-done
`;

async function login() {
  await page.goto(`${base}/login`, { waitUntil: "domcontentloaded" });
  await page.locator('input[type="email"]').fill(account.email);
  await page.locator('input[type="password"]').fill(account.password);
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await page.waitForURL("**/dashboard**");
}

let deploymentId = null;
try {
  await login();
  const listed = await sessionFetch("/api/v1/instances");
  for (const item of listed.payload.instances ?? []) {
    if (!["TERMINATED", "FAILED"].includes(item.status) && item.name.startsWith("phase2c-")) {
      await sessionFetch(`/api/v1/instances/${item.id}/terminate`, {
        method: "POST",
        body: { acknowledge_data_loss: true }
      });
      await waitStatus(item.id, ["TERMINATED"]);
    }
  }
  const offers = (await (await fetch(`${base}/api/v1/public/offers`)).json()).offers;
  const offer = offers.find(
    (item) =>
      item.model === "NVIDIA GeForce RTX 5080" &&
      item.location === location &&
      item.deployable
  );
  if (!offer) throw new Error(`${location} RTX 5080 offer unavailable`);
  const quote = await sessionFetch(
    `/api/v1/public/pricing/quote?offer_id=${offer.id}&template_id=jupyterlab&gpu_count=${gpuCount}&storage_gb=${Math.max(40, gpuCount * 20)}`
  );
  const deployed = await sessionFetch("/api/v1/instances", {
    method: "POST",
    headers: {
      "Idempotency-Key": `phase2c-nccl-${gpuCount}-${Date.now()}`
    },
    body: {
      name: `phase2c-nccl-${gpuCount}-${Date.now()}`,
      offer_id: offer.id,
      template_id: "jupyterlab",
      gpu_count: gpuCount,
      storage_gb: Math.max(40, gpuCount * 20),
      ssh_key_id: "",
      expected_pricing_version: quote.payload.pricing_version,
      expected_policy_version: quote.payload.policy_version,
      expected_hourly_usd: quote.payload.totals.per_hour_usd,
      confirm_price_change: false,
      env: {}
    }
  });
  if (deployed.status !== 202) throw new Error(JSON.stringify(deployed));
  deploymentId = deployed.payload.id;
  await waitStatus(deploymentId, ["READY"]);
  await page.goto(`${base}/dashboard/instances/${deploymentId}`, {
    waitUntil: "domcontentloaded"
  });
  const [popup] = await Promise.all([
    page.waitForEvent("popup"),
    page.getByRole("button", { name: "Open JupyterLab" }).click()
  ]);
  await popup.waitForURL((url) => url.pathname.startsWith("/workspace/"), {
    timeout: 30_000,
    waitUntil: "domcontentloaded"
  });
  await popup.locator(".jp-LabShell").waitFor({ timeout: 60_000 });
  await popup.waitForTimeout(2000);

  const result = await popup.evaluate(
    async ({ probe, runner }) => {
      const base = window.location.pathname.match(/^\/workspace\/[0-9a-f]{32}\//)?.[0];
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
            "X-XSRFToken": decodeURIComponent(xsrf),
            ...(options.headers ?? {})
          }
        });
        const text = await response.text();
        if (!response.ok) throw new Error(`${relative}: ${response.status} ${text}`);
        return text ? JSON.parse(text) : {};
      };
      await request("api/contents/nccl_probe.py", {
        method: "PUT",
        body: JSON.stringify({ type: "file", format: "text", content: probe })
      });
      await request("api/contents/run_nccl_matrix.sh", {
        method: "PUT",
        body: JSON.stringify({ type: "file", format: "text", content: runner })
      });
      const terminal = await request("api/terminals", {
        method: "POST",
        body: JSON.stringify({})
      });
      const wsScheme = window.location.protocol === "https:" ? "wss:" : "ws:";
      const terminalOutput = await new Promise((resolve, reject) => {
        const socket = new WebSocket(
          `${wsScheme}//${window.location.host}${base}terminals/websocket/${terminal.name}`
        );
        let output = "";
        const timeout = setTimeout(() => {
          socket.close();
          reject(new Error(`NCCL matrix timed out; tail: ${output.slice(-400)}`));
        }, 300_000);
        socket.onopen = () =>
          socket.send(
            JSON.stringify([
              "stdin",
              "bash /workspace/run_nccl_matrix.sh\r"
            ])
          );
        socket.onmessage = (event) => {
          try {
            const message = JSON.parse(event.data);
            if (message[0] === "stdout") output += message[1];
          } catch {
            output += String(event.data);
          }
          if (output.includes("NCCL_MATRIX_DONE")) {
            clearTimeout(timeout);
            socket.close();
            resolve(output);
          }
        };
        socket.onerror = () => {
          clearTimeout(timeout);
          reject(new Error("NCCL terminal WebSocket failed"));
        };
      });
      const files = {};
      for (const name of [
        "default",
        "p2p_disabled",
        "shm_disabled",
        "ring_simple",
        "tree_simple",
        "p2p_disabled_ring",
        "numa_affinity",
        "numa_affinity_p2p_disabled"
      ]) {
        const file = await request(
          `api/contents/nccl-results/${name}.log?content=1`
        );
        files[name] = file.content;
      }
      return { terminal_tail: terminalOutput.slice(-300), files };
    },
    { probe, runner }
  );
  for (const [name, contents] of Object.entries(result.files)) {
    fs.writeFileSync(path.join(workDir, `${name}.log`), contents, {
      mode: 0o600
    });
  }
  fs.writeFileSync(
    path.join(workDir, "summary.json"),
    JSON.stringify(
      {
        deployment_id: deploymentId,
        location,
        gpu_count: gpuCount,
        files: Object.keys(result.files)
      },
      null,
      2
    ) + "\n",
    { mode: 0o600 }
  );
  console.log(JSON.stringify({ deployment_id: deploymentId, files: Object.keys(result.files) }));
} finally {
  if (deploymentId) {
    await sessionFetch(`/api/v1/instances/${deploymentId}/terminate`, {
      method: "POST",
      body: { acknowledge_data_loss: true }
    }).catch(() => undefined);
    await waitStatus(deploymentId, ["TERMINATED"]).catch(() => undefined);
  }
  await browser.close();
}
