import { chromium } from "@playwright/test";
import assert from "node:assert/strict";

const BASE_URL = process.env.CORESOME_E2E_URL ?? "http://100.119.169.43:8443";
const INSTANCE_NAME = "focus-regression-instance";
let detailPolls = 0;

const browser = await chromium.launch({
  executablePath: process.env.CORESOME_CHROME ?? "/usr/bin/google-chrome",
  headless: true,
  args: ["--no-sandbox"]
});
const context = await browser.newContext({
  viewport: { width: 1280, height: 900 }
});

await context.addInitScript(() => {
  const original = window.setTimeout.bind(window);
  window.setTimeout = (callback, delay, ...args) =>
    original(callback, delay === 12_000 ? 80 : delay, ...args);
});

const deployment = {
  id: "dep-focus-regression",
  name: INSTANCE_NAME,
  status: "READY",
  status_reason: "ready",
  gpu: {
    model: "NVIDIA GeForce RTX 5080",
    count: 1,
    vram_per_gpu_mb: 16303,
    aggregate_vram_mb: 16303,
    aggregate_vram_note: "Physically distributed"
  },
  resources: {
    vcpus: 8,
    memory_mb: 16384,
    storage_gb: 20,
    storage_type: "local encrypted ephemeral SSD"
  },
  template_id: "pytorch-cuda",
  location: "Bistrița, Romania",
  created_at: "2026-12-18T08:00:00Z",
  updated_at: "2026-12-18T08:00:00Z",
  ready_at: "2026-12-18T08:01:00Z",
  terminated_at: null,
  estimated_cost_usd: 0.27,
  hourly_estimate_usd: 0.27,
  pricing: {
    quote_id: "focusquote1234567890",
    engine_version: 3,
    pricing_version: 2,
    policy_version: 1,
    currency: "USD",
    test_pricing: true,
    legacy_snapshot: false,
    configuration: {
      gpu_count: 1,
      vcpus: 8,
      memory_mb: 16384,
      memory_gib: 16,
      storage_gib: 20,
      included_storage_gib: 20,
      additional_storage_gib: 0
    },
    components: [
      {
        id: "gpu",
        label: "GPU rental",
        quantity: 1,
        quantity_unit: "GPU",
        unit_rate_usd: 0.27,
        rate_unit: "GPU-hour",
        included: false,
        cost_per_minute_usd: 0.0045,
        cost_per_hour_usd: 0.27,
        cost_per_24h_usd: 6.48,
        cost_per_30d_usd: 194.4,
        stopped_cost_per_hour_usd: 0.27
      }
    ],
    totals: {
      per_minute_usd: 0.0045,
      per_hour_usd: 0.27,
      per_24h_usd: 6.48,
      per_30d_usd: 194.4
    },
    stopped_totals: {
      per_minute_usd: 0.0045,
      per_hour_usd: 0.27,
      per_24h_usd: 6.48,
      per_30d_usd: 194.4
    },
    rates: {
      gpu_hour_usd: 0.27,
      additional_storage_gib_month_usd: 0.03
    },
    units: {
      gpu: "GPU-hour",
      vcpu: "vCPU",
      memory: "GiB",
      storage: "GiB",
      additional_storage: "GiB-month",
      hours_per_day: 24,
      days_per_month: 30,
      hours_per_month: 720
    },
    standard_package: {
      vcpus_per_gpu: 8,
      nominal_vram_gib_per_gpu: 16,
      ram_ratio_to_nominal_vram: 1,
      ram_gib_per_gpu: 16,
      included_storage_gib_per_gpu: 20
    },
    policy: {
      provisioning_charged: false,
      gpu_rental_includes_standard_package: true,
      cpu_ram_included_in_gpu_price: true,
      included_storage_in_gpu_price: true,
      additional_storage_billed_while_reserved: true,
      gpu_rental_charged_while_stopped: true,
      stopped_policy: "Reserved capacity is charged until termination."
    }
  },
  pricing_test_data: true,
  ssh: null,
  stopped_resource_policy: "Reserved capacity is charged until termination.",
  terminated_data_policy: "Permanent termination destroys local data.",
  progress: [],
  events: []
};

await context.route("**/api/v1/**", async (route) => {
  const request = route.request();
  const pathname = new URL(request.url()).pathname;
  if (pathname === "/api/v1/instances/events") {
    await route.fulfill({ status: 503, body: "Stream unavailable in this test." });
    return;
  }
  if (pathname === "/api/v1/auth/session") {
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({
        authenticated: true,
        user: {
          id: "usr-focus",
          email: "focus@coresome.test",
          display_name: "Focus Tester",
          role: "customer",
          status: "APPROVED",
          email_verified: true,
          can_deploy: true,
          credit_balance_usd: 50,
          created_at: 1,
          approved_at: 1,
          last_login_at: 1
        }
      })
    });
    return;
  }
  if (pathname === "/api/v1/instances/dep-focus-regression") {
    detailPolls += 1;
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify(deployment)
    });
    return;
  }
  if (pathname === "/api/v1/instances/dep-focus-regression/metrics") {
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({
        deployment_id: deployment.id,
        metrics: [],
        gpu: [],
        latest: null,
        sampled_at: "2026-12-18T08:02:00Z",
        refresh_after_s: 15
      })
    });
    return;
  }
  await route.continue();
});

try {
  const page = await context.newPage();
  await page.goto(
    `${BASE_URL}/dashboard/instances/dep-focus-regression`,
    { waitUntil: "domcontentloaded" }
  );
  await page.getByRole("heading", { name: INSTANCE_NAME }).waitFor();
  await page
    .getByRole("button", { name: "Terminate", exact: true })
    .click();
  const confirmation = page.locator("#terminate-name");
  await confirmation.waitFor();
  await confirmation.focus();

  const pollsBeforeTyping = detailPolls;
  for (const [index, character] of [...INSTANCE_NAME].entries()) {
    await page.keyboard.type(character);
    assert.equal(
      await confirmation.evaluate((element) => document.activeElement === element),
      true,
      `focus lost after character ${index + 1}`
    );
    await page.waitForTimeout(45);
  }
  assert.ok(detailPolls > pollsBeforeTyping, "telemetry polling did not run");
  assert.equal(await confirmation.inputValue(), INSTANCE_NAME);

  await confirmation.evaluate((element) => element.setSelectionRange(6, 6));
  await page.waitForTimeout(250);
  const selection = await confirmation.evaluate((element) => ({
    focused: document.activeElement === element,
    start: element.selectionStart,
    end: element.selectionEnd
  }));
  assert.deepEqual(selection, { focused: true, start: 6, end: 6 });

  await confirmation.press("Control+A");
  await confirmation.press("Backspace");
  await page.keyboard.insertText(INSTANCE_NAME);
  assert.equal(await confirmation.inputValue(), INSTANCE_NAME);
  assert.equal(
    await confirmation.evaluate((element) => document.activeElement === element),
    true
  );
  console.log(
    `CONFIRMATION_FOCUS_OK polls=${detailPolls} typed=${INSTANCE_NAME.length}`
  );
} finally {
  await browser.close();
}
