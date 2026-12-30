import assert from "node:assert/strict";
import { chromium } from "@playwright/test";

const baseUrl = (
  process.env.CORESOME_ADMIN_NAV_LOCAL_URL ?? "http://127.0.0.1:4173"
).replace(/\/$/, "");
const browser = await chromium.launch({
  executablePath: process.env.CORESOME_CHROME ?? "/usr/bin/google-chrome",
  headless: true,
  args: ["--no-sandbox", "--no-proxy-server"],
});

const now = "2026-12-20T09:00:00Z";
const gib = 1024 ** 3;
const cacheModels = ["flux2-klein-4b-fp8", "wan2.2-ti2v-5b"];
const cacheFixture = {
  host_id: "rig4", name: "Rig 4", budget_bytes: 200 * gib, used_bytes: 40 * gib,
  free_bytes: 160 * gib, filesystem_available_bytes: 1500 * gib,
  integrity_checked: "metadata", reservation_protocol: 1, reserved_bytes: 0,
  entries: cacheModels.map((cache_id) => ({
    cache_id, model_id: cache_id, revision: "a".repeat(40), total_bytes: 12 * gib,
    state: "missing", pinned: true, license: "Apache-2.0",
  })),
};
const ticket = {
  id: "sup-navigation-test",
  subject: "Navigation regression ticket",
  status: "OPEN",
  category: "technical_issue",
  category_label: "Technical issue",
  updated_at: now,
  created_at: now,
  unread: false,
  customer: {
    id: "usr-customer",
    display_name: "Customer Tester",
    email: "customer@coresome.test",
  },
  assigned_to: null,
};

function session(role, adminOrigin) {
  const admin = role === "admin";
  return {
    authenticated: true,
    user: {
      id: admin ? "usr-admin" : "usr-customer",
      email: admin ? "owner@coresome.test" : "customer@coresome.test",
      display_name: admin ? "Owner" : "Customer Tester",
      role,
      status: "APPROVED",
      email_verified: true,
      can_deploy: true,
      credit_balance_usd: admin ? 500 : 125,
      admin_origin: adminOrigin ?? null,
      created_at: now,
      approved_at: now,
      last_login_at: now,
    },
  };
}

const adminOverview = {
  generated_at: now,
  infrastructure: {
    summary: { hosts_online: 4, hosts_total: 4 },
    standard_package: {
      hardware_qualified_gpus: 20,
      rentable_gpus: 20,
      currently_available_gpus: 20,
      capacity_shortfall: 0,
    },
    operations: {},
    locations: [
      {
        id: "loc_bistrita",
        name: "Bistrița, Romania",
        country_code: "RO",
        status: "OPERATIONAL",
        hosts_total: 3,
        hosts_online: 3,
        gpus_installed: 15,
        hardware_qualified_gpus: 15,
        standard_package_rentable_gpus: 15,
        currently_available_gpus: 15,
        reserved_or_rented_gpus: 0,
        physical_storage_available_bytes: 4 * 1024 ** 4,
        hosts: [{ host_id: "rig1", name: "Rig 1", status: "ONLINE" }],
      },
    ],
    hosts: [],
    gpus: [],
    standard_capacity: [{
      host_id: "rig1", guaranteed_capacity: 4, hardware_qualified_count: 4, capacity_shortfall: 0,
      cpu: {installed:4, healthy:4, qualified:4, rented:0, threads:36, reserved_cpu:0,
        allocatable_cpu:17, pressure:{utilization:41.0, cpu_some:1, io_full:0, iowait:0, memory_full:0},
        configurations:[{count:1,minimum:2,balanced:4,maximum:11}],restrictions:[]},
    }],
    model_cache: [cacheFixture],
  },
  customers: [],
  instances: [],
  pricing: [],
  standard_package_policy: {
    vcpus_per_gpu: 8,
    ram_ratio_to_nominal_vram: 1,
    included_storage_gib_per_gpu: 20,
    additional_storage_gib_month_usd: 0.03,
    policy_version: 1,
    updated_at: now,
  },
  templates: [],
  security_events: [],
  support: { total_tickets: 1, active_tickets: 1, unread_tickets: 0 },
  launch_state: {
    public_access: false,
    public_launch_blocked: true,
    blockers: ["test launch gate"],
  },
};

async function installRoutes(context, role, adminOrigin = null, cache = {}) {
  await context.route("**/api/v1/**", async (route) => {
    const request = route.request();
    const path = new URL(request.url()).pathname;
    const ok = (body) =>
      route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify(body),
      });
    if (path === "/api/v1/auth/session") return ok(session(role, adminOrigin));
    if (path === "/api/v1/account/notifications") {
      return ok({ unread_count: 0, items: [] });
    }
    if (path === "/api/v1/account/preferences") return ok({ ok: true });
    if (path === "/api/v1/dashboard") {
      return ok({
        generated_at: now,
        summary: {
          account_status: "APPROVED",
          can_deploy: true,
          running_instances: 0,
          active_instances: 0,
          reserved_gpus: 0,
          balance_usd: 125,
          open_usage_usd: 0,
          available_after_open_usage_usd: 125,
          current_spending_rate_usd: 0,
          estimated_remaining_seconds: null,
          support_unread_count: 0,
        },
        recent_instances: [],
        recent_activity: [],
        notifications: [],
      });
    }
    if (path === "/api/v1/admin/overview") {
      if (role !== "admin") {
        return route.fulfill({
          status: 403,
          contentType: "application/json",
          body: JSON.stringify({ error: "ADMIN_REQUIRED" }),
        });
      }
      const { infrastructure } = adminOverview;
      const cacheData = cache.data ?? cacheFixture;
      return ok({ ...adminOverview, infrastructure: {
        ...infrastructure,
        summary: { ...infrastructure.summary, model_cache_used_bytes: cacheData.used_bytes },
        model_cache: [cacheData],
      } });
    }
    if (path === "/api/v1/admin/model-cache/rig4/sync" && cache.download) {
      assert.equal(role, "admin");
      assert.equal(request.method(), "POST");
      cache.download(request.postDataJSON());
      return ok({ state: "pending" });
    }
    if (path === "/api/v1/admin/support/tickets") {
      return ok({
        tickets: [ticket],
        total: 1,
        limit: 25,
        offset: 0,
        has_more: false,
        categories: {},
        statuses: {},
      });
    }
    if (path === `/api/v1/admin/support/tickets/${ticket.id}`) {
      return ok({
        ...ticket,
        description: "Queue navigation test",
        messages: [],
        can_reply: true,
        deployment: null,
      });
    }
    return route.fulfill({
      status: 404,
      contentType: "application/json",
      body: JSON.stringify({ error: "NOT_FOUND", path }),
    });
  });
}

try {
  // A stale private admin_origin value is ignored: browser administration
  // always stays on the current public application origin.
  const linkContext = await browser.newContext({ viewport: { width: 1440, height: 1000 } });
  await installRoutes(linkContext, "admin", "https://private-admin.invalid");
  const linkPage = await linkContext.newPage();
  await linkPage.goto(`${baseUrl}/dashboard`, { waitUntil: "domcontentloaded" });
  await linkPage.locator(".overview-page").waitFor({ timeout: 30_000 });
  const externalDestination = linkPage
    .locator(".app-admin-nav")
    .getByRole("link", { name: "Operations", exact: true });
  assert.equal(await externalDestination.getAttribute("href"), "/admin");
  assert.equal(await externalDestination.getAttribute("target"), null);
  assert.equal(await externalDestination.locator(".app-nav-external").count(), 0);
  await linkContext.close();

  // The URL query is the source of truth for admin sections, including reload
  // and browser back/forward traversal.
  const context = await browser.newContext({ viewport: { width: 1440, height: 1000 } });
  await installRoutes(context, "admin", baseUrl);
  const page = await context.newPage();
  const pageErrors = [];
  page.on("pageerror", (error) => pageErrors.push(error.name));
  await page.goto(`${baseUrl}/dashboard`, { waitUntil: "domcontentloaded" });
  await page.locator(".overview-page").waitFor({ timeout: 30_000 });
  const operationsLink = page.getByRole("link", { name: "Operations", exact: true });
  assert.equal(await operationsLink.getAttribute("target"), null);
  await operationsLink.click();
  await page.waitForURL(`${baseUrl}/admin`);
  await page.getByRole("heading", { name: "Operations", exact: true }).waitFor();
  await page.getByRole("heading", { name: "Infrastructure locations" }).waitFor();
  await page.getByText("CPU choices", { exact: true }).click();
  await page.getByText("1 GPU · 2–11 vCPUs · 4 balanced", {exact:true}).waitFor();
  await page.getByText("0 reserved · 17 allocatable", {exact:true}).waitFor();
  await page.getByText("41% busy", {exact:true}).click();
  await page.getByText("I/O wait 0% · CPU stalls 1%", {exact:true}).waitFor();
  await page.setViewportSize({width:390,height:844});
  assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth+1));
  await page.setViewportSize({width:1440,height:1000});
  assert.equal(await page.locator(".admin-support").count(), 0);
  assert.equal(
    await page.getByRole("link", { name: "Operations", exact: true }).getAttribute("aria-current"),
    "page",
  );

  await page.getByRole("link", { name: "Support queue", exact: true }).click();
  await page.waitForURL(`${baseUrl}/admin?tab=support`);
  await page.getByRole("heading", { name: "Support queue", exact: true }).waitFor();
  await page.getByRole("heading", { name: "Ticket queue" }).waitFor();
  await page.locator(".admin-support-queue").getByText(ticket.subject, { exact: true }).waitFor();
  assert.equal(
    await page.getByRole("link", { name: "Support queue", exact: true }).getAttribute("aria-current"),
    "page",
  );

  await page.reload({ waitUntil: "domcontentloaded" });
  await page.getByRole("heading", { name: "Support queue", exact: true }).waitFor();
  await page.locator(".admin-support-queue").getByText(ticket.subject, { exact: true }).waitFor();
  await page.getByRole("link", { name: "Operations", exact: true }).click();
  await page.waitForURL(`${baseUrl}/admin`);
  await page.getByRole("heading", { name: "Operations", exact: true }).waitFor();
  await page.goBack();
  await page.waitForURL(`${baseUrl}/admin?tab=support`);
  await page.getByRole("heading", { name: "Support queue", exact: true }).waitFor();
  await page.goForward();
  await page.waitForURL(`${baseUrl}/admin`);
  await page.getByRole("heading", { name: "Operations", exact: true }).waitFor();

  await page.getByRole("link", { name: "Customer workspace", exact: true }).click();
  await page.waitForURL(`${baseUrl}/dashboard`);
  await page.locator(".overview-page").waitFor({ timeout: 30_000 });
  assert.equal(await page.locator(".app-admin-nav").count(), 1);
  assert.deepEqual(pageErrors, []);
  await context.close();

  for (const [width, theme] of [[375, "light"], [390, "dark"], [768, "light"], [1024, "dark"], [1440, "light"], [1920, "dark"]]) {
    const cacheContext = await browser.newContext({ viewport: { width, height: 900 } });
    await cacheContext.addInitScript((value) => localStorage.setItem("coresome-theme-preference", value), theme);
    const data = structuredClone(cacheFixture);
    const requested = [];
    await installRoutes(cacheContext, "admin", baseUrl, { data, download(payload) {
      requested.push(payload.cache_ids);
      data.reserved_bytes = 12 * gib;
      data.entries[1].progress = { state: "downloading", bytes_downloaded: 4 * gib, total_bytes: 12 * gib };
    } });
    const cachePage = await cacheContext.newPage();
    await cachePage.goto(`${baseUrl}/admin?tab=models`);
    const model = cachePage.getByRole("combobox", { name: "Model to cache on Rig 4" });
    const download = cachePage.getByRole("button", { name: "Download model", exact: true });
    await model.selectOption(cacheModels[1]);
    await download.click();
    await cachePage.getByText(/reserved for import/).waitFor();
    await cachePage.getByText("downloading", { exact: true }).waitFor();
    assert.deepEqual(requested, [[cacheModels[1]]]);
    assert.equal(await download.isDisabled(), true);
    assert.equal(await cachePage.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true);
    if (width <= 768) {
      assert.equal(await cachePage.locator(".model-cache-panel .responsive-table").evaluateAll((tables) => (
        tables.every((table) => table.scrollWidth <= table.clientWidth)
      )), true);
    }
    if (process.env.CORESOME_CACHE_SCREENSHOTS && [390, 1440].includes(width)) {
      await cachePage.locator(".model-cache-panel").screenshot({ path: `${process.env.CORESOME_CACHE_SCREENSHOTS}/cache-${width}-${theme}.png` });
    }
    await cacheContext.close();
  }

  const deniedContext = await browser.newContext({ viewport: { width: 1440, height: 1000 } });
  await installRoutes(deniedContext, "customer");
  const deniedPage = await deniedContext.newPage();
  await deniedPage.goto(`${baseUrl}/admin?tab=support`, { waitUntil: "domcontentloaded" });
  await deniedPage.getByText("Administrator access required", { exact: true }).waitFor({ timeout: 30_000 });
  await deniedContext.close();

  console.log("ADMIN_NAVIGATION_LOCAL_OK operations=true support=true history=true same_tab=true unauthorized=true cache_desktop_mobile=true");
} finally {
  await browser.close();
}
